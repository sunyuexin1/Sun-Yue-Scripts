import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
import threading
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
import warnings
from urllib3.exceptions import InsecureRequestWarning

# 忽略 SSL 警告
warnings.simplefilter('ignore', InsecureRequestWarning)

class NofollowCheckerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("外链 Nofollow 检查工具")
        self.root.geometry("900x700")
        self.root.minsize(700, 500)
        
        # 创建主框架
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 添加说明标签
        info_label = ttk.Label(
            main_frame, 
            text="输入网站的 Sitemap URL，点击'开始检查'按钮检查所有页面中的外部链接是否添加了 nofollow 属性。", 
            wraplength=880
        )
        info_label.pack(fill=tk.X, pady=(0, 10))
        
        # URL 输入区域
        url_frame = ttk.Frame(main_frame)
        url_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(url_frame, text="Sitemap URL:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.url_var = tk.StringVar(value="https://demo025.mktdrive.com/sitemap.xml")
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, width=70)
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 按钮区域
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.check_button = ttk.Button(button_frame, text="开始检查", command=self.start_checking)
        self.check_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.check_button, "开始检查 Sitemap 中所有 URL 的外部链接")
        
        self.clear_button = ttk.Button(button_frame, text="清空结果", command=self.clear_results)
        self.clear_button.pack(side=tk.LEFT)
        self.create_tooltip(self.clear_button, "清空结果区域")
        
        # 进度条
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(main_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(0, 10))
        
        # 结果显示区域
        result_frame = ttk.LabelFrame(main_frame, text="检查结果")
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, height=30)
        self.result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 检查标志
        self.is_checking = False
        
        # 初始提示信息
        self.log("欢迎使用外链 Nofollow 检查工具")
        self.log("请输入网站的 Sitemap URL 并点击'开始检查'按钮")
        self.log("工具将检查 Sitemap 中的所有页面，并验证外部链接是否添加了 nofollow 属性")
    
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
    
    def log(self, message):
        """向结果文本框添加消息"""
        self.result_text.insert(tk.END, message + "\n")
        self.result_text.see(tk.END)  # 自动滚动到底部
    
    def clear_results(self):
        """清空结果文本框"""
        self.result_text.delete(1.0, tk.END)
        self.log("结果已清空")
    
    def start_checking(self):
        """启动检查线程"""
        if self.is_checking:
            messagebox.showinfo("提示", "检查已在进行中，请等待完成。")
            return
        
        sitemap_url = self.url_var.get().strip()
        if not sitemap_url:
            messagebox.showwarning("警告", "请输入 Sitemap URL。")
            return
        
        # 清空结果并更新UI
        self.clear_results()
        self.is_checking = True
        self.check_button.config(state=tk.DISABLED)
        self.status_var.set("检查中...")
        self.progress_var.set(0)
        
        self.log(f"开始检查: {sitemap_url}")
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_nofollow, args=(sitemap_url,))
        thread.daemon = True
        thread.start()
    
    def check_nofollow(self, sitemap_url):
        """在后台线程中检查外部链接的 nofollow 属性"""
        try:
            self.log(f"正在获取站点地图: {sitemap_url}")
            
            # 获取 sitemap 中的所有 URL
            urls = self.fetch_sitemap_urls(sitemap_url)
            
            if not urls:
                self.log("站点地图中未找到 URL。")
                self.root.after(0, self.on_check_complete)
                return
            
            self.log(f"在站点地图中找到 {len(urls)} 个 URL。")
            
            # 对每个 URL 进行检查
            for i, url in enumerate(urls):
                self.check_links(url)
                # 更新进度条
                progress = (i + 1) / len(urls) * 100
                self.root.after(0, lambda p=progress: self.progress_var.set(p))
                self.root.after(0, lambda u=url, p=progress: self.status_var.set(f"已检查 {i+1}/{len(urls)}: {u}"))
            
            self.log("检查完成。")
        except Exception as e:
            self.log(f"检查过程中出错: {str(e)}")
        finally:
            self.root.after(0, self.on_check_complete)
    
    def on_check_complete(self):
        """检查完成后更新 UI"""
        self.is_checking = False
        self.check_button.config(state=tk.NORMAL)
        self.status_var.set("就绪")
    
    def fetch_sitemap_urls(self, sitemap_url):
        """递归获取 sitemap.xml 中的所有 URL"""
        try:
            # 禁用 SSL 验证
            response = requests.get(sitemap_url, verify=False)
            response.raise_for_status()

            # 解析 sitemap XML
            root = ET.fromstring(response.text)
            urls = []

            # 查找 <loc> 标签，提取当前 sitemap 中的 URL
            # 如果是 Sitemap 索引文件，则解析每个子 sitemap
            if root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}sitemapindex":
                # 处理 Sitemap 索引文件，获取每个子 sitemap 的 URL
                for sitemap in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}sitemap"):
                    loc = sitemap.find("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
                    if loc is not None:
                        self.log(f"找到子站点地图: {loc.text}")
                        urls.extend(self.fetch_sitemap_urls(loc.text))
            else:
                # 处理普通的 sitemap 文件，获取每个页面的 URL
                for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                    urls.append(loc.text)

            return urls
        except requests.exceptions.RequestException as e:
            self.log(f"获取站点地图时出错: {e}")
            return []
    
    def check_links(self, url):
        """检查页面中的所有 a 标签的链接，判断外部链接是否有 rel='nofollow'"""
        try:
            # 在主线程中更新状态
            self.root.after(0, lambda: self.log(f"正在检查页面: {url}"))
            
            response = requests.get(url, verify=False)
            response.raise_for_status()

            # 解析 HTML 内容
            soup = BeautifulSoup(response.text, 'html.parser')

            # 获取页面的域名
            domain = urlparse(url).netloc

            # 统计数据
            total_external_links = 0
            nofollow_links = 0
            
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
                    
                    if 'nofollow' not in rel:
                        self.root.after(0, lambda h=href: self.log(f"外部链接未添加 nofollow: {h}"))
                    else:
                        nofollow_links += 1
                        self.root.after(0, lambda h=href: self.log(f"外部链接已添加 nofollow: {h}"))
            
            # 显示统计结果
            if total_external_links > 0:
                self.root.after(0, lambda t=total_external_links, n=nofollow_links: 
                               self.log(f"页面 {url} 有 {t} 个外部链接，其中 {n} 个添加了 nofollow ({n/t*100:.1f}%)"))
            else:
                self.root.after(0, lambda: self.log(f"页面 {url} 没有外部链接"))

        except requests.exceptions.RequestException as e:
            self.root.after(0, lambda: self.log(f"获取页面 {url} 时出错: {e}"))

def main():
    root = tk.Tk()
    app = NofollowCheckerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main() 