import threading
import tkinter as tk
from tkinter import messagebox, filedialog
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, unquote
import time
import csv
import re
import string
import os


# ================= 新增：获取图片大小的函数 =================
def get_image_size(img_url, session):
    """获取图片文件大小，返回格式化后的字符串"""
    try:
        # 尝试HEAD请求获取文件大小（更高效）
        response = session.head(img_url, allow_redirects=True, timeout=5)
        if response.status_code == 200:
            content_length = response.headers.get('Content-Length')
            if content_length:
                size_bytes = int(content_length)
                # 转换为合适的单位
                if size_bytes < 1024:
                    return f"{size_bytes} B"
                elif size_bytes < 1024 * 1024:
                    return f"{size_bytes / 1024:.2f} KB"
                else:
                    return f"{size_bytes / (1024 * 1024):.2f} MB"

        # HEAD请求失败时，尝试GET请求获取头部信息
        response = session.get(img_url, stream=True, timeout=5)
        if response.status_code == 200:
            content_length = response.headers.get('Content-Length')
            if content_length:
                size_bytes = int(content_length)
                if size_bytes < 1024:
                    return f"{size_bytes} B"
                elif size_bytes < 1024 * 1024:
                    return f"{size_bytes / 1024:.2f} KB"
                else:
                    return f"{size_bytes / (1024 * 1024):.2f} MB"

        return "未知大小（状态码异常）"

    except requests.exceptions.RequestException as e:
        return f"获取失败：{str(e)[:20]}..."
    except Exception as e:
        return f"错误：{str(e)[:10]}..."


# ================= 图片alt检查相关函数 =================
def is_english(text):
    allowed_punct = set(string.punctuation + '–—’‘“”"\'\'.,:;!?()[]{}<>/\\|@#$%^&*-_=+`~')
    for c in text:
        if c.isalpha() and (u'\u0041' <= c <= u'\u005A' or u'\u0061' <= c <= u'\u007A'):
            continue
        if c.isdigit():
            continue
        if c in allowed_punct or c.isspace():
            continue
        if c in ['–', '—', '’', '‘', '“', '”']:
            continue
        if re.search(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04FF]', c):
            return False
        if ord(c) > 127:
            return False
    return True


def has_chinese(text):
    return re.search(r'[\u4e00-\u9fff]', text) is not None


def is_internal_img(src, domain):
    if not src:
        return False
    if src.strip().lower().startswith('tel:'):
        return False
    parsed = urlparse(src)
    return (parsed.netloc == '' or parsed.netloc == domain)


def get_links_bs(soup, url, domain):
    links = set()
    for tag in soup.find_all('a', href=True):
        link = urljoin(url, tag['href'])
        if link.startswith('mailto:') or link.startswith('javascript:'):
            continue
        if any(link.lower().endswith(ext) for ext in
               ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.bmp', '.ico', '.mp4', '.avi', '.mov', '.wmv',
                '.flv', '.mkv']):
            continue
        if 'page=' in link.lower() or '/page/' in link.lower():
            continue
        parsed = urlparse(link)
        if parsed.netloc == '' or parsed.netloc == domain:
            links.add(link.split('#')[0].rstrip('/'))
    return links


def check_images_on_page_selenium(driver, url, domain, session):
    try:
        driver.get(url)
        time.sleep(1.5)
        html = driver.page_source
        soup = BeautifulSoup(html, 'html.parser')
        images = soup.find_all('img')
        results = []

        page_title = soup.title.string if soup.title else '无标题'

        for img in images:
            src = img.get('src', '')
            src_decoded = unquote(src)
            img_url = urljoin(url, src)

            # 新增：获取图片大小
            image_size = "未检测"
            if src and is_internal_img(src, domain):
                image_size = get_image_size(img_url, session)

            parent = img.parent
            context = ''
            if parent:
                parent_id = parent.get('id', '')
                parent_class = parent.get('class', [])
                parent_class_str = ' '.join(parent_class) if parent_class else ''

                if parent_id:
                    context = f"父元素ID: {parent_id}"
                elif parent_class_str:
                    context = f"父元素Class: {parent_class_str}"

                prev_sibling = img.previous_sibling
                if prev_sibling and hasattr(prev_sibling, 'text') and prev_sibling.text.strip():
                    context += f" 前文本: {prev_sibling.text.strip()[:30]}"

                next_sibling = img.next_sibling
                if next_sibling and hasattr(next_sibling, 'text') and next_sibling.text.strip():
                    context += f" 后文本: {next_sibling.text.strip()[:30]}"

            img_simplified = f"<img src=\"{src}\" "
            if img.has_attr('alt'):
                img_simplified += f"alt=\"{img.get('alt', '')}\" "
            if img.has_attr('class'):
                img_simplified += f"class=\"{' '.join(img.get('class', []))}\" "
            if img.has_attr('id'):
                img_simplified += f"id=\"{img.get('id', '')}\" "
            img_simplified += "/>"

            width = img.get('width', '')
            height = img.get('height', '')
            size_info = f"尺寸: {width}x{height}" if width and height else ""

            if not is_internal_img(src, domain):
                continue

            if not img.has_attr('alt'):
                img_info = f"{img_simplified} | {context} | {size_info} | 页面标题: {page_title}"
                results.append((url, img_info, '', '缺少alt属性', image_size))
            else:
                alt = img.get('alt', '')
                if alt.strip() == '':
                    img_info = f"{img_simplified} | {context} | {size_info} | 页面标题: {page_title}"
                    results.append((url, img_info, alt, 'alt为空', image_size))
                elif not is_english(alt):
                    results.append((url, img_simplified, alt, 'alt非英文', image_size))

            filename = src_decoded.split('/')[-1]
            if has_chinese(filename):
                results.append((url, img_simplified, img.get('alt', ''), '图片文件名为中文', image_size))

        links = get_links_bs(soup, url, domain)
        return results, links
    except Exception as e:
        return [('页面加载失败', str(e), '页面错误', '', '')], set()


def crawl_and_check_selenium(base_url, max_depth=3, delay=0.5):
    domain = urlparse(base_url).netloc
    visited = set()
    results = []
    chrome_options = Options()
    chrome_options.add_argument('--headless')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--window-size=1920,1080')
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

    # 新增：创建requests会话用于获取图片大小
    session = requests.Session()
    session.headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }

    total_urls_checked = 0  # 定义外部作用域变量

    def crawl(url, depth):
        nonlocal total_urls_checked  # 正确引用外部作用域变量
        if url in visited or depth > max_depth:
            return
        visited.add(url)
        total_urls_checked += 1
        print(f'正在检查 [{total_urls_checked}]: {url} (深度: {depth}/{max_depth})')

        # 传递session用于获取图片大小
        page_results, links = check_images_on_page_selenium(driver, url, domain, session)
        results.extend(page_results)

        time.sleep(delay)
        sorted_links = sorted(links)
        for link in sorted_links:
            crawl(link, depth + 1)

    print(f'开始检查网站: {base_url}')
    print(f'域名: {domain}')
    print(f'最大深度: {max_depth}')

    start_time = time.time()
    crawl(base_url, 1)
    end_time = time.time()

    # 关闭会话
    session.close()
    print(f'检查完成!')
    print(f'共检查了 {total_urls_checked} 个URL')
    print(f'发现 {len(results)} 个问题')
    print(f'耗时: {end_time - start_time:.2f} 秒')

    driver.quit()
    return results, domain


# ================= 跳转深度检查相关类 =================
class URLRedirectChecker:
    def __init__(self, base_url, max_depth=3, delay=0.5):
        self.base_url = base_url.rstrip('/')
        self.domain = urlparse(base_url).netloc
        self.visited = set()
        self.max_depth = max_depth
        self.delay = delay
        self.session = requests.Session()
        self.results = []  # (url, path_depth)

    def is_internal(self, url):
        parsed = urlparse(url)
        return parsed.netloc == '' or parsed.netloc == self.domain

    def get_links(self, url):
        try:
            resp = self.session.get(url, timeout=10)
            soup = BeautifulSoup(resp.text, 'html.parser')
            links = set()
            for tag in soup.find_all('a', href=True):
                link = urljoin(url, tag['href'])
                if link.startswith('mailto:') or link.startswith('javascript:'):
                    continue
                if any(link.lower().endswith(ext) for ext in
                       ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.bmp', '.ico', '.mp4', '.avi', '.mov',
                        '.wmv', '.flv', '.mkv']):
                    continue
                if 'page=' in link.lower() or '/page/' in link.lower():
                    continue
                if self.is_internal(link):
                    links.add(link.split('#')[0].rstrip('/'))
            return links
        except Exception:
            return set()

    def get_url_path_depth(self, url):
        path = urlparse(url).path
        parts = [p for p in path.strip('/').split('/') if p]
        return len(parts) + 1 if path.strip('/') else 1

    def crawl(self, url):
        if url in self.visited:
            return
        self.visited.add(url)
        depth = self.get_url_path_depth(url)
        print(f'[DEBUG] 正在爬取: {url} | 路径深度: {depth}')
        if depth > self.max_depth:
            self.results.append((url, depth))
        try:
            time.sleep(self.delay)
            for link in self.get_links(url):
                self.crawl(link)
        except Exception as e:
            print(f'[DEBUG] 爬取失败: {url} | 错误: {e}')

    def run(self):
        self.crawl(self.base_url)

    def write_report(self, export_dir):
        filename = f'{self.domain}_redirect_report.csv'
        full_path = os.path.join(export_dir, filename)

        with open(full_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
            fieldnames = ['URL', '路径深度']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for url, depth in self.results:
                writer.writerow({'URL': url, '路径深度': depth})

        return full_path


# ================= 报告生成函数 =================
def generate_optimized_report(results, domain, export_dir):
    """生成优化后的报告，按URL分组，包含图片大小信息"""
    # 创建按URL分组的字典
    url_groups = {}
    for row in results:
        url, img_info, alt, issue_type, image_size = row
        if url not in url_groups:
            url_groups[url] = []
        url_groups[url].append((img_info, alt, issue_type, image_size))

    # 生成文件名
    filename = f'{domain}_optimized_report.csv'
    full_path = os.path.join(export_dir, filename)

    with open(full_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
        # 新增：CSV字段添加图片大小
        fieldnames = ['分组', '页面URL', '问题数量', '图片信息', 'alt内容', '问题类型', '图片大小']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()

        # 写入每个URL组
        for url, issues in url_groups.items():
            # 写入URL分组标题行
            writer.writerow({
                '分组': 'URL分组',
                '页面URL': url,
                '问题数量': len(issues),
                '图片信息': '',
                'alt内容': '',
                '问题类型': '',
                '图片大小': ''
            })

            # 写入该URL下的所有问题
            for img_info, alt, issue_type, image_size in issues:
                writer.writerow({
                    '分组': '问题详情',
                    '页面URL': '',
                    '问题数量': '',
                    '图片信息': img_info,
                    'alt内容': alt,
                    '问题类型': issue_type,
                    '图片大小': image_size  # 新增：写入图片大小
                })

            # 每组之间添加空行分隔
            writer.writerow({})

    return full_path


# ================= GUI集成 =================
class MultiCheckGUI:
    def __init__(self, master):
        self.master = master
        master.title('网站检测工具')
        master.geometry('650x400')

        # 标题
        self.title_label = tk.Label(master, text='网站图片Alt属性及大小检测工具', font=('Arial', 12, 'bold'))
        self.title_label.pack(pady=10)

        # URL输入区域
        self.url_frame = tk.Frame(master)
        self.url_frame.pack(pady=5, fill=tk.X, padx=20)
        self.url_label = tk.Label(self.url_frame, text='网站URL:')
        self.url_label.pack(side=tk.LEFT)
        self.url_entry = tk.Entry(self.url_frame, width=50)
        self.url_entry.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        # 深度设置区域
        self.depth_frame = tk.Frame(master)
        self.depth_frame.pack(pady=5, fill=tk.X, padx=20)
        self.depth_label = tk.Label(self.depth_frame, text='最大深度:')
        self.depth_label.pack(side=tk.LEFT)
        self.depth_entry = tk.Entry(self.depth_frame, width=10)
        self.depth_entry.insert(0, '3')
        self.depth_entry.pack(side=tk.LEFT, padx=5)

        # 检测模式选择区域
        self.mode_frame = tk.Frame(master)
        self.mode_frame.pack(pady=10)
        self.mode_var = tk.StringVar(value='alt')
        self.alt_radio = tk.Radiobutton(self.mode_frame, text='图片alt及大小检查', variable=self.mode_var, value='alt')
        self.alt_radio.pack(side=tk.LEFT, padx=15)
        self.redirect_radio = tk.Radiobutton(self.mode_frame, text='跳转深度检查', variable=self.mode_var,
                                             value='redirect')
        self.redirect_radio.pack(side=tk.LEFT, padx=15)

        # 导出文件夹选择区域
        self.path_frame = tk.Frame(master)
        self.path_frame.pack(pady=5, fill=tk.X, padx=20)
        self.path_label = tk.Label(self.path_frame, text='导出路径:')
        self.path_label.pack(side=tk.LEFT)
        self.path_entry = tk.Entry(self.path_frame)
        self.path_entry.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        self.browse_button = tk.Button(self.path_frame, text='浏览', command=self.browse_folder)
        self.browse_button.pack(side=tk.LEFT, padx=5)

        # 开始按钮和进度显示
        self.start_button = tk.Button(master, text='开始检测', command=self.start_check, font=('Arial', 10))
        self.start_button.pack(pady=15)
        self.progress_label = tk.Label(master, text='', justify=tk.LEFT, wraplength=600, fg='#333333')
        self.progress_label.pack(pady=5, padx=20)

    def browse_folder(self):
        folder_selected = filedialog.askdirectory()
        if folder_selected:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, folder_selected)

    def start_check(self):
        url = self.url_entry.get().strip()
        try:
            depth = int(self.depth_entry.get().strip())
        except Exception:
            depth = 3
        export_dir = self.path_entry.get().strip()

        if not url:
            messagebox.showerror('错误', '请输入网站首页URL')
            return
        if not export_dir:
            messagebox.showerror('错误', '请选择导出文件夹')
            return

        self.start_button.config(state=tk.DISABLED)
        self.progress_label.config(text='正在检测，请稍候...')
        mode = self.mode_var.get()
        threading.Thread(target=self.run_check, args=(url, depth, mode, export_dir)).start()

    def run_check(self, url, depth, mode, export_dir):
        try:
            if mode == 'alt':
                results, domain = crawl_and_check_selenium(url, max_depth=depth)
                full_path = generate_optimized_report(results, domain, export_dir)

                # 统计信息
                total_issues = len(results)
                missing_alt = sum(1 for r in results if r[3] == '缺少alt属性')
                empty_alt = sum(1 for r in results if r[3] == 'alt为空')
                non_english = sum(1 for r in results if r[3] == 'alt非英文')
                chinese_filename = sum(1 for r in results if r[3] == '图片文件名为中文')
                affected_urls = len(set(r[0] for r in results))

                # 优化弹窗信息
                summary = (
                    f"检测完成！\n\n"
                    f"总览统计：\n"
                    f"• 发现问题总数：{total_issues}个\n"
                    f"• 受影响页面数：{affected_urls}个\n\n"
                    f"问题分类：\n"
                    f"• 缺少alt属性：{missing_alt}个\n"
                    f"• alt属性为空：{empty_alt}个\n"
                    f"• alt非英文内容：{non_english}个\n"
                    f"• 图片文件名为中文：{chinese_filename}个\n\n"
                    f"详细报告已保存至：\n{full_path}\n"
                    f"报告包含图片大小信息（单位：B/KB/MB）"
                )

                self.progress_label.config(text=summary)
                messagebox.showinfo('检测完成', summary)
            else:
                checker = URLRedirectChecker(url, max_depth=depth)
                checker.run()
                full_path = checker.write_report(export_dir)

                deep_urls = len(checker.results)
                very_deep = sum(1 for r in checker.results if r[1] > 5)

                summary = (
                    f"跳转深度检测完成！\n\n"
                    f"总览统计：\n"
                    f"• 超过最大深度的URL：{deep_urls}个\n"
                    f"• 深度大于5的URL：{very_deep}个\n\n"
                    f"详细报告已保存至：\n{full_path}"
                )

                self.progress_label.config(text=summary)
                messagebox.showinfo('检测完成', summary)
        except Exception as e:
            error_msg = f"检测失败：\n{str(e)}"
            self.progress_label.config(text=error_msg)
            messagebox.showerror('错误', error_msg)
        finally:
            self.start_button.config(state=tk.NORMAL)


if __name__ == '__main__':
    root = tk.Tk()
    app = MultiCheckGUI(root)
    root.mainloop()