import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox, filedialog
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import warnings
import ssl
import csv
import os
from urllib3.exceptions import InsecureRequestWarning
from queue import Queue
import time

# 忽略 SSL 警告
warnings.simplefilter('ignore', InsecureRequestWarning)

# 添加带重试机制的HTTP请求函数
def get_with_retry(url, max_retries=3, timeout=30):
    """
    执行带有重试机制的HTTP GET请求
    
    参数:
    url (str): 要请求的URL
    max_retries (int): 最大重试次数
    timeout (int): 请求超时时间（秒）
    
    返回:
    requests.Response: 响应对象
    
    异常:
    requests.exceptions.RequestException: 如果所有重试都失败
    """
    session = requests.Session()
    retry_strategy = Retry(
        total=max_retries,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"]  # 仅允许这些方法重试
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    try:
        return session.get(url, verify=False, timeout=timeout)
    except requests.exceptions.SSLError as e:
        # 如果是SSL错误，尝试不同的SSL版本
        try:
            # 创建自定义的SSLContext
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            # 尝试使用TLS 1.2
            context.options |= ssl.OP_NO_SSLv2 | ssl.OP_NO_SSLv3 | ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
            
            # 使用自定义的SSLContext重试请求
            return session.get(url, verify=False, timeout=timeout)
        except Exception:
            # 如果仍然失败，抛出原始异常
            raise e

class WebsiteCrawlerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("网站深度检查工具")
        self.root.geometry("900x700")
        self.root.minsize(700, 500)
        
        # 创建主框架
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 添加说明标签
        info_label = ttk.Label(
            main_frame, 
            text="输入网站的域名，选择要执行的检查类型，然后点击相应的'开始检查'按钮。工具将从首页开始，通过深度搜索方式访问网站的其他页面。", 
            wraplength=880
        )
        info_label.pack(fill=tk.X, pady=(0, 10))
        
        # URL 输入区域
        url_frame = ttk.Frame(main_frame)
        url_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(url_frame, text="网站域名:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.url_var = tk.StringVar(value="https://demo025.mktdrive.com")
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, width=70)
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 深度设置
        depth_frame = ttk.Frame(main_frame)
        depth_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(depth_frame, text="爬取深度:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.depth_var = tk.IntVar(value=3)
        self.depth_spinbox = ttk.Spinbox(depth_frame, from_=1, to=10, textvariable=self.depth_var, width=5)
        self.depth_spinbox.pack(side=tk.LEFT)
        self.create_tooltip(self.depth_spinbox, "设置爬取的最大深度，1表示只爬取首页，2表示爬取首页和首页链接的页面，以此类推")
        
        # 最大页面数设置
        ttk.Label(depth_frame, text="最大页面数:").pack(side=tk.LEFT, padx=(20, 5))
        
        self.max_pages_var = tk.IntVar(value=100)
        self.max_pages_spinbox = ttk.Spinbox(depth_frame, from_=1, to=1000, textvariable=self.max_pages_var, width=5)
        self.max_pages_spinbox.pack(side=tk.LEFT)
        self.create_tooltip(self.max_pages_spinbox, "设置最多爬取的页面数量，避免爬取过多页面")
        
        # 创建选项卡控件
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        
        # 创建 H1 标签检查选项卡
        self.h1_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.h1_frame, text="H1 标签检查")
        
        # 创建 Nofollow 检查选项卡
        self.nofollow_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.nofollow_frame, text="外链 Nofollow 检查")
        
        # 初始化两个选项卡的内容
        self.setup_h1_tab()
        self.setup_nofollow_tab()
        
        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 检查标志
        self.is_checking_h1 = False
        self.is_checking_nofollow = False
        
        # 存储 H1 检查结果的数据结构
        self.h1_results = []
        
        # 存储 Nofollow 检查结果的数据结构
        self.nofollow_results = []
        
        # 存储已访问的URL
        self.visited_urls = set()
        
        # 存储待访问的URL队列
        self.url_queue = Queue()
    
    def setup_h1_tab(self):
        """设置 H1 标签检查选项卡的内容"""
        # 按钮区域
        button_frame = ttk.Frame(self.h1_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.h1_check_button = ttk.Button(button_frame, text="开始检查 H1 标签", command=self.start_h1_checking)
        self.h1_check_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.h1_check_button, "从首页开始，通过深度搜索检查所有页面的 H1 标签")
        
        self.h1_clear_button = ttk.Button(button_frame, text="清空结果", command=self.clear_h1_results)
        self.h1_clear_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.h1_clear_button, "清空结果区域")
        
        self.h1_export_button = ttk.Button(button_frame, text="导出结果", command=self.export_h1_results)
        self.h1_export_button.pack(side=tk.LEFT)
        self.create_tooltip(self.h1_export_button, "将检查结果导出为CSV文件")
        self.h1_export_button.config(state=tk.DISABLED)  # 初始状态为禁用
        
        # 进度条
        self.h1_progress_var = tk.DoubleVar()
        self.h1_progress_bar = ttk.Progressbar(self.h1_frame, variable=self.h1_progress_var, maximum=100)
        self.h1_progress_bar.pack(fill=tk.X, pady=(0, 10))
        
        # 结果显示区域
        result_frame = ttk.LabelFrame(self.h1_frame, text="检查结果")
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        self.h1_result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, height=25)
        self.h1_result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 初始提示信息
        self.h1_log("欢迎使用 H1 标签检查工具")
        self.h1_log("请输入网站域名并点击'开始检查 H1 标签'按钮")
        self.h1_log("工具将从首页开始，通过深度搜索检查所有页面是否有且仅有一个 H1 标签")
    
    def setup_nofollow_tab(self):
        """设置 Nofollow 检查选项卡的内容"""
        # 按钮区域
        button_frame = ttk.Frame(self.nofollow_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.nofollow_check_button = ttk.Button(button_frame, text="开始检查外链 Nofollow", command=self.start_nofollow_checking)
        self.nofollow_check_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.nofollow_check_button, "从首页开始，通过深度搜索检查所有页面的外部链接是否添加了 nofollow 属性")
        
        self.nofollow_clear_button = ttk.Button(button_frame, text="清空结果", command=self.clear_nofollow_results)
        self.nofollow_clear_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.nofollow_clear_button, "清空结果区域")
        
        self.nofollow_export_button = ttk.Button(button_frame, text="导出结果", command=self.export_nofollow_results)
        self.nofollow_export_button.pack(side=tk.LEFT)
        self.create_tooltip(self.nofollow_export_button, "将检查结果导出为CSV文件")
        self.nofollow_export_button.config(state=tk.DISABLED)  # 初始状态为禁用
        
        # 进度条
        self.nofollow_progress_var = tk.DoubleVar()
        self.nofollow_progress_bar = ttk.Progressbar(self.nofollow_frame, variable=self.nofollow_progress_var, maximum=100)
        self.nofollow_progress_bar.pack(fill=tk.X, pady=(0, 10))
        
        # 结果显示区域
        result_frame = ttk.LabelFrame(self.nofollow_frame, text="检查结果")
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        self.nofollow_result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, height=25)
        self.nofollow_result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 初始提示信息
        self.nofollow_log("欢迎使用外链 Nofollow 检查工具")
        self.nofollow_log("请输入网站域名并点击'开始检查外链 Nofollow'按钮")
        self.nofollow_log("工具将从首页开始，通过深度搜索检查所有页面，并验证外部链接是否添加了 nofollow 属性")
        self.nofollow_log("检查完成后，可以点击'导出结果'按钮将结果导出为 CSV 文件")
    
    def create_tooltip(self, widget, text):
        """为控件添加工具提示"""
        def enter(event):
            tooltip = tk.Toplevel(widget)
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{event.x_root+15}+{event.y_root+10}")
            label = ttk.Label(tooltip, text=text, background="#ffffe0", 
                             relief="solid", borderwidth=1, padding=(5, 2))
            label.pack()
            
            # 保存 tooltip 引用到 widget 对象
            widget.tooltip = tooltip
        
        def leave(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
                del widget.tooltip
        
        widget.bind("<Enter>", enter)
        widget.bind("<Leave>", leave)
    
    # H1 标签检查相关方法
    def h1_log(self, message):
        """向 H1 结果文本框添加消息"""
        self.h1_result_text.insert(tk.END, message + "\n")
        self.h1_result_text.see(tk.END)  # 自动滚动到底部
    
    def clear_h1_results(self):
        """清空 H1 结果文本框和结果数据"""
        self.h1_result_text.delete(1.0, tk.END)
        self.h1_results = []  # 清空结果数据
        self.h1_export_button.config(state=tk.DISABLED)  # 禁用导出按钮
        self.h1_log("结果已清空")
    
    def start_h1_checking(self):
        """启动 H1 检查线程"""
        if self.is_checking_h1:
            messagebox.showinfo("提示", "H1 标签检查已在进行中，请等待完成。")
            return
        
        domain = self.url_var.get().strip()
        if not domain:
            messagebox.showwarning("警告", "请输入网站域名。")
            return
        
        # 确保域名格式正确
        if not domain.startswith(('http://', 'https://')):
            domain = 'https://' + domain
        
        # 清空结果并更新UI
        self.clear_h1_results()
        self.is_checking_h1 = True
        self.h1_check_button.config(state=tk.DISABLED)
        self.status_var.set("检查 H1 标签中...")
        self.h1_progress_var.set(0)
        
        # 清空已访问的URL集合和队列
        self.visited_urls = set()
        self.url_queue = Queue()
        
        # 将首页添加到队列
        self.url_queue.put((domain, 1))  # (URL, 深度)
        
        self.h1_log(f"开始检查 H1 标签: {domain}")
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_h1_tags)
        thread.daemon = True
        thread.start()
    
    def check_h1_tags(self):
        """在后台线程中检查 H1 标签"""
        try:
            max_depth = self.depth_var.get()
            max_pages = self.max_pages_var.get()
            checked_count = 0
            
            while not self.url_queue.empty() and checked_count < max_pages:
                url, depth = self.url_queue.get()
                
                # 如果URL已经访问过，则跳过
                if url in self.visited_urls:
                    continue
                
                # 标记URL为已访问
                self.visited_urls.add(url)
                
                # 检查当前页面的H1标签
                self.check_h1_tag(url)
                checked_count += 1
                
                # 更新进度条和状态
                progress = min(checked_count / max_pages * 100, 100)
                self.root.after(0, lambda p=progress: self.h1_progress_var.set(p))
                self.root.after(0, lambda u=url, c=checked_count: self.status_var.set(f"已检查 {c} 个页面: {u}"))
                
                # 如果未达到最大深度，则获取页面中的链接并添加到队列
                if depth < max_depth:
                    try:
                        response = get_with_retry(url)
                        response.raise_for_status()
                        soup = BeautifulSoup(response.text, 'html.parser')
                        
                        # 获取页面的域名
                        domain = urlparse(url).netloc
                        
                        # 查找所有链接
                        for a_tag in soup.find_all('a', href=True):
                            href = a_tag['href']
                            # 处理相对URL
                            full_url = urljoin(url, href)
                            parsed_url = urlparse(full_url)
                            
                            # 只处理同一域名下的链接，且不包含锚点
                            if parsed_url.netloc == domain and parsed_url.scheme in ('http', 'https') and not parsed_url.fragment:
                                # 规范化URL（移除查询参数等）
                                normalized_url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
                                
                                # 如果URL未访问过，则添加到队列
                                if normalized_url not in self.visited_urls:
                                    self.url_queue.put((normalized_url, depth + 1))
                    except Exception as e:
                        self.root.after(0, lambda u=url, e=e: self.h1_log(f"获取链接时出错 ({u}): {e}"))
            
            self.h1_log(f"检查完成，共检查了 {checked_count} 个页面。")
        except Exception as e:
            self.h1_log(f"检查过程中出错: {str(e)}")
        finally:
            self.root.after(0, self.on_h1_check_complete)
    
    def on_h1_check_complete(self):
        """H1 检查完成后更新 UI"""
        self.is_checking_h1 = False
        self.h1_check_button.config(state=tk.NORMAL)
        self.h1_export_button.config(state=tk.NORMAL)  # 启用导出按钮
        self.status_var.set("就绪")
    
    def check_h1_tag(self, url):
        """检查页面是否有且仅有一个 h1 标签，并获取 H1 标签内容"""
        try:
            # 使用带重试机制的请求函数
            response = get_with_retry(url)
            response.raise_for_status()

            # 解析 HTML 内容
            soup = BeautifulSoup(response.text, 'html.parser')

            # 查找所有 h1 标签
            h1_tags = soup.find_all("h1")
            
            # 创建结果项
            result_item = {
                'url': url,
                'h1_count': len(h1_tags),
                'h1_content': [],
                'h1_html': [],  # 存储 H1 标签的 HTML 代码
                'status': 'success'
            }
            
            # 获取 H1 标签内容和 HTML 代码
            for h1 in h1_tags:
                result_item['h1_content'].append(h1.get_text(strip=True))
                result_item['h1_html'].append(str(h1))
            
            # 将结果添加到结果列表
            self.h1_results.append(result_item)

            if len(h1_tags) == 1:
                h1_content = h1_tags[0].get_text(strip=True)
                h1_html = str(h1_tags[0])
                self.root.after(0, lambda: self.h1_log(f"'{url}' 有且仅有一个 <h1> 标签:"))
                self.root.after(0, lambda: self.h1_log(f"  内容: '{h1_content}'"))
                self.root.after(0, lambda: self.h1_log(f"  HTML: {h1_html}"))
            elif len(h1_tags) == 0:
                self.root.after(0, lambda: self.h1_log(f"'{url}' 没有 <h1> 标签。"))
            else:
                h1_contents = [h1.get_text(strip=True) for h1 in h1_tags]
                h1_htmls = [str(h1) for h1 in h1_tags]
                self.root.after(0, lambda: self.h1_log(f"'{url}' 有 {len(h1_tags)} 个 <h1> 标签:"))
                for i, (content, html) in enumerate(zip(h1_contents, h1_htmls)):
                    self.root.after(0, lambda i=i, c=content, h=html: self.h1_log(f"  {i+1}. 内容: '{c}'"))
                    self.root.after(0, lambda i=i, h=html: self.h1_log(f"     HTML: {h}"))

        except requests.exceptions.SSLError as e:
            self.root.after(0, lambda: self.h1_log(f"SSL 错误 ({url}): {e}"))
            # 尝试使用不同的SSL设置
            try:
                session = requests.Session()
                response = session.get(url, verify=False, timeout=30)
                response.raise_for_status()
                
                # 解析 HTML 内容
                soup = BeautifulSoup(response.text, 'html.parser')
                h1_tags = soup.find_all("h1")
                
                # 创建结果项
                result_item = {
                    'url': url,
                    'h1_count': len(h1_tags),
                    'h1_content': [],
                    'h1_html': [],
                    'status': 'success (retry)'
                }
                
                # 获取 H1 标签内容和 HTML 代码
                for h1 in h1_tags:
                    result_item['h1_content'].append(h1.get_text(strip=True))
                    result_item['h1_html'].append(str(h1))
                
                # 将结果添加到结果列表
                self.h1_results.append(result_item)
                
                if len(h1_tags) == 1:
                    h1_content = h1_tags[0].get_text(strip=True)
                    h1_html = str(h1_tags[0])
                    self.root.after(0, lambda: self.h1_log(f"'{url}' 有且仅有一个 <h1> 标签: (重试成功)"))
                    self.root.after(0, lambda: self.h1_log(f"  内容: '{h1_content}'"))
                    self.root.after(0, lambda: self.h1_log(f"  HTML: {h1_html}"))
                elif len(h1_tags) == 0:
                    self.root.after(0, lambda: self.h1_log(f"'{url}' 没有 <h1> 标签。(重试成功)"))
                else:
                    h1_contents = [h1.get_text(strip=True) for h1 in h1_tags]
                    h1_htmls = [str(h1) for h1 in h1_tags]
                    self.root.after(0, lambda: self.h1_log(f"'{url}' 有 {len(h1_tags)} 个 <h1> 标签: (重试成功)"))
                    for i, (content, html) in enumerate(zip(h1_contents, h1_htmls)):
                        self.root.after(0, lambda i=i, c=content, h=html: self.h1_log(f"  {i+1}. 内容: '{c}'"))
                        self.root.after(0, lambda i=i, h=html: self.h1_log(f"     HTML: {h}"))
            except Exception as retry_e:
                self.root.after(0, lambda: self.h1_log(f"重试也失败了 ({url}): {retry_e}"))
                # 记录失败的结果
                self.h1_results.append({
                    'url': url,
                    'h1_count': 0,
                    'h1_content': [],
                    'h1_html': [],
                    'status': f'error: {retry_e}'
                })
        except requests.exceptions.RequestException as e:
            self.root.after(0, lambda: self.h1_log(f"获取页面 {url} 时出错: {e}"))
            # 记录失败的结果
            self.h1_results.append({
                'url': url,
                'h1_count': 0,
                'h1_content': [],
                'h1_html': [],
                'status': f'error: {e}'
            })
    
    def export_h1_results(self):
        """导出 H1 检查结果为 CSV 文件"""
        if not self.h1_results:
            messagebox.showinfo("提示", "没有可导出的结果。")
            return
        
        # 打开文件对话框，选择保存位置
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
            title="保存 H1 检查结果"
        )
        
        if not file_path:  # 用户取消了保存
            return
        
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
                # 创建 CSV writer
                csv_writer = csv.writer(csvfile)
                
                # 写入表头
                csv_writer.writerow(["URL", "H1 标签数量", "H1 标签内容", "H1 标签 HTML", "状态"])
                
                # 写入数据
                for result in self.h1_results:
                    h1_content_str = "; ".join(result['h1_content']) if result['h1_content'] else ""
                    h1_html_str = "; ".join(result['h1_html']) if result['h1_html'] else ""
                    csv_writer.writerow([
                        result['url'],
                        result['h1_count'],
                        h1_content_str,
                        h1_html_str,
                        result['status']
                    ])
            
            # 显示导出成功的消息框
            messagebox.showinfo("成功", f"结果已成功导出到 {file_path}")
            
            # 尝试打开导出的文件
            try:
                os.startfile(file_path)  # 仅在 Windows 上有效
            except:
                # 如果 os.startfile 不可用，则只显示成功消息
                pass
        except Exception as e:
            messagebox.showerror("错误", f"导出结果时出错: {str(e)}")
    
    # Nofollow 检查相关方法
    def nofollow_log(self, message):
        """向 Nofollow 结果文本框添加消息"""
        self.nofollow_result_text.insert(tk.END, message + "\n")
        self.nofollow_result_text.see(tk.END)  # 自动滚动到底部
    
    def clear_nofollow_results(self):
        """清空 Nofollow 结果文本框和结果数据"""
        self.nofollow_result_text.delete(1.0, tk.END)
        self.nofollow_results = []  # 清空结果数据
        self.nofollow_export_button.config(state=tk.DISABLED)  # 禁用导出按钮
        self.nofollow_log("结果已清空")
    
    def start_nofollow_checking(self):
        """启动 Nofollow 检查线程"""
        if self.is_checking_nofollow:
            messagebox.showinfo("提示", "外链 Nofollow 检查已在进行中，请等待完成。")
            return
        
        domain = self.url_var.get().strip()
        if not domain:
            messagebox.showwarning("警告", "请输入网站域名。")
            return
        
        # 确保域名格式正确
        if not domain.startswith(('http://', 'https://')):
            domain = 'https://' + domain
        
        # 清空结果并更新UI
        self.clear_nofollow_results()
        self.is_checking_nofollow = True
        self.nofollow_check_button.config(state=tk.DISABLED)
        self.status_var.set("检查外链 Nofollow 中...")
        self.nofollow_progress_var.set(0)
        
        # 清空已访问的URL集合和队列
        self.visited_urls = set()
        self.url_queue = Queue()
        
        # 将首页添加到队列
        self.url_queue.put((domain, 1))  # (URL, 深度)
        
        self.nofollow_log(f"开始检查外链 Nofollow: {domain}")
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_nofollow)
        thread.daemon = True
        thread.start()
    
    def check_nofollow(self):
        """在后台线程中检查外部链接的 nofollow 属性"""
        try:
            max_depth = self.depth_var.get()
            max_pages = self.max_pages_var.get()
            checked_count = 0
            
            while not self.url_queue.empty() and checked_count < max_pages:
                url, depth = self.url_queue.get()
                
                # 如果URL已经访问过，则跳过
                if url in self.visited_urls:
                    continue
                
                # 标记URL为已访问
                self.visited_urls.add(url)
                
                # 检查当前页面的外链
                self.check_links(url)
                checked_count += 1
                
                # 更新进度条和状态
                progress = min(checked_count / max_pages * 100, 100)
                self.root.after(0, lambda p=progress: self.nofollow_progress_var.set(p))
                self.root.after(0, lambda u=url, c=checked_count: self.status_var.set(f"已检查外链 Nofollow {c}/{max_pages}: {u}"))
                
                # 如果未达到最大深度，则获取页面中的链接并添加到队列
                if depth < max_depth:
                    try:
                        response = get_with_retry(url)
                        response.raise_for_status()
                        soup = BeautifulSoup(response.text, 'html.parser')
                        
                        # 获取页面的域名
                        domain = urlparse(url).netloc
                        
                        # 查找所有链接
                        for a_tag in soup.find_all('a', href=True):
                            href = a_tag['href']
                            # 处理相对URL
                            full_url = urljoin(url, href)
                            parsed_url = urlparse(full_url)
                            
                            # 只处理同一域名下的链接，且不包含锚点
                            if parsed_url.netloc == domain and parsed_url.scheme in ('http', 'https') and not parsed_url.fragment:
                                # 规范化URL（移除查询参数等）
                                normalized_url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
                                
                                # 如果URL未访问过，则添加到队列
                                if normalized_url not in self.visited_urls:
                                    self.url_queue.put((normalized_url, depth + 1))
                    except Exception as e:
                        self.root.after(0, lambda u=url, e=e: self.nofollow_log(f"获取链接时出错 ({u}): {e}"))
            
            self.nofollow_log(f"检查完成，共检查了 {checked_count} 个页面。")
        except Exception as e:
            self.nofollow_log(f"检查过程中出错: {str(e)}")
        finally:
            self.root.after(0, self.on_nofollow_check_complete)
    
    def on_nofollow_check_complete(self):
        """Nofollow 检查完成后更新 UI"""
        self.is_checking_nofollow = False
        self.nofollow_check_button.config(state=tk.NORMAL)
        self.nofollow_export_button.config(state=tk.NORMAL)  # 启用导出按钮
        self.status_var.set("就绪")
        
        # 添加提示消息，告诉用户可以导出结果
        if self.nofollow_results:
            self.nofollow_log("\n===== 检查完成 =====")
            self.nofollow_log("您可以点击\"导出结果\"按钮，将检查结果导出为 CSV 文件。")
            self.nofollow_log("导出的文件包含所有页面的外链统计信息和详细的外链数据。")
    
    def check_links(self, url):
        """检查页面中的所有 a 标签的链接，判断外部链接是否有 rel='nofollow'"""
        try:
            # 在主线程中更新状态
            self.root.after(0, lambda: self.nofollow_log(f"正在检查页面: {url}"))
            
            # 使用带重试机制的请求函数
            response = get_with_retry(url)
            response.raise_for_status()

            # 解析 HTML 内容
            soup = BeautifulSoup(response.text, 'html.parser')

            # 获取页面的域名
            domain = urlparse(url).netloc

            # 统计数据
            total_external_links = 0
            nofollow_links = 0
            
            # 存储外部链接信息
            external_links = []
            
            # 查找所有 a 标签
            for a_tag in soup.find_all('a', href=True):
                href = a_tag['href']
                # 确保链接是完整的 URL
                if not href.startswith(('http://', 'https://')):
                    continue
                
                parsed_href = urlparse(href)

                # 如果 href 的域名与当前页面的域名不同
                if parsed_href.netloc and parsed_href.netloc != domain:
                    total_external_links += 1
                    # 检查 rel 属性中是否包含 nofollow
                    rel = a_tag.get('rel', [])
                    if isinstance(rel, str):
                        rel = rel.split()
                    
                    has_nofollow = 'nofollow' in rel
                    
                    # 存储链接信息
                    link_info = {
                        'url': href,
                        'has_nofollow': has_nofollow,
                        'text': a_tag.get_text(strip=True),
                        'html': str(a_tag)
                    }
                    external_links.append(link_info)
                    
                    if not has_nofollow:
                        self.root.after(0, lambda h=href: self.nofollow_log(f"外部链接未添加 nofollow: {h}"))
                    else:
                        nofollow_links += 1
                        self.root.after(0, lambda h=href: self.nofollow_log(f"外部链接已添加 nofollow: {h}"))
            
            # 创建结果项
            result_item = {
                'page_url': url,
                'total_external_links': total_external_links,
                'nofollow_links': nofollow_links,
                'external_links': external_links,
                'status': 'success'
            }
            
            # 将结果添加到结果列表
            self.nofollow_results.append(result_item)
            
            # 显示统计结果
            if total_external_links > 0:
                self.root.after(0, lambda t=total_external_links, n=nofollow_links: 
                               self.nofollow_log(f"页面 {url} 有 {t} 个外部链接，其中 {n} 个添加了 nofollow ({n/t*100:.1f}%)"))
            else:
                self.root.after(0, lambda: self.nofollow_log(f"页面 {url} 没有外部链接"))

        except requests.exceptions.SSLError as e:
            self.root.after(0, lambda: self.nofollow_log(f"SSL 错误 ({url}): {e}"))
            # 尝试使用不同的SSL设置
            try:
                session = requests.Session()
                response = session.get(url, verify=False, timeout=30)
                response.raise_for_status()
                
                # 解析 HTML 内容
                soup = BeautifulSoup(response.text, 'html.parser')
                domain = urlparse(url).netloc
                total_external_links = 0
                nofollow_links = 0
                
                # 存储外部链接信息
                external_links = []
                
                # 查找所有 a 标签
                for a_tag in soup.find_all('a', href=True):
                    href = a_tag['href']
                    if not href.startswith(('http://', 'https://')):
                        continue
                    
                    parsed_href = urlparse(href)
                    if parsed_href.netloc and parsed_href.netloc != domain:
                        total_external_links += 1
                        rel = a_tag.get('rel', [])
                        if isinstance(rel, str):
                            rel = rel.split()
                        
                        has_nofollow = 'nofollow' in rel
                        
                        # 存储链接信息
                        link_info = {
                            'url': href,
                            'has_nofollow': has_nofollow,
                            'text': a_tag.get_text(strip=True),
                            'html': str(a_tag)
                        }
                        external_links.append(link_info)
                        
                        if not has_nofollow:
                            self.root.after(0, lambda h=href: self.nofollow_log(f"外部链接未添加 nofollow: {h} (重试成功)"))
                        else:
                            nofollow_links += 1
                            self.root.after(0, lambda h=href: self.nofollow_log(f"外部链接已添加 nofollow: {h} (重试成功)"))
                
                # 创建结果项
                result_item = {
                    'page_url': url,
                    'total_external_links': total_external_links,
                    'nofollow_links': nofollow_links,
                    'external_links': external_links,
                    'status': 'success (retry)'
                }
                
                # 将结果添加到结果列表
                self.nofollow_results.append(result_item)
                
                # 显示统计结果
                if total_external_links > 0:
                    self.root.after(0, lambda t=total_external_links, n=nofollow_links: 
                                   self.nofollow_log(f"页面 {url} 有 {t} 个外部链接，其中 {n} 个添加了 nofollow ({n/t*100:.1f}%) (重试成功)"))
                else:
                    self.root.after(0, lambda: self.nofollow_log(f"页面 {url} 没有外部链接 (重试成功)"))
            except Exception as retry_e:
                self.root.after(0, lambda: self.nofollow_log(f"重试也失败了 ({url}): {retry_e}"))
                # 记录失败的结果
                self.nofollow_results.append({
                    'page_url': url,
                    'total_external_links': 0,
                    'nofollow_links': 0,
                    'external_links': [],
                    'status': f'error: {retry_e}'
                })
        except requests.exceptions.RequestException as e:
            self.root.after(0, lambda: self.nofollow_log(f"获取页面 {url} 时出错: {e}"))
            # 记录失败的结果
            self.nofollow_results.append({
                'page_url': url,
                'total_external_links': 0,
                'nofollow_links': 0,
                'external_links': [],
                'status': f'error: {e}'
            })
    
    def export_nofollow_results(self):
        """导出 Nofollow 检查结果为 CSV 文件"""
        if not self.nofollow_results:
            messagebox.showinfo("提示", "没有可导出的结果。")
            return
        
        # 打开文件对话框，选择保存位置
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
            title="保存 Nofollow 检查结果"
        )
        
        if not file_path:  # 用户取消了保存
            return
        
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
                # 创建 CSV writer
                csv_writer = csv.writer(csvfile)
                
                # 写入表头
                csv_writer.writerow(["页面 URL", "外部链接总数", "Nofollow 链接数", "Nofollow 比例", "状态"])
                
                # 写入页面级别数据
                for result in self.nofollow_results:
                    total = result['total_external_links']
                    nofollow = result['nofollow_links']
                    ratio = f"{nofollow/total*100:.1f}%" if total > 0 else "N/A"
                    
                    csv_writer.writerow([
                        result['page_url'],
                        total,
                        nofollow,
                        ratio,
                        result['status']
                    ])
                
                # 添加空行
                csv_writer.writerow([])
                csv_writer.writerow(["详细外链信息"])
                csv_writer.writerow(["页面 URL", "外链 URL", "是否有 Nofollow", "链接文本", "链接 HTML"])
                
                # 写入详细的外链数据
                for result in self.nofollow_results:
                    page_url = result['page_url']
                    for link in result['external_links']:
                        csv_writer.writerow([
                            page_url,
                            link['url'],
                            "是" if link['has_nofollow'] else "否",
                            link['text'],
                            link['html']
                        ])
            
            # 显示导出成功的消息框
            messagebox.showinfo("成功", f"结果已成功导出到 {file_path}")
            
            # 尝试打开导出的文件
            try:
                os.startfile(file_path)  # 仅在 Windows 上有效
            except:
                # 如果 os.startfile 不可用，则只显示成功消息
                pass
        except Exception as e:
            messagebox.showerror("错误", f"导出结果时出错: {str(e)}")

def main():
    root = tk.Tk()
    app = WebsiteCrawlerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()