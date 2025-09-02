import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
import threading
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
import warnings
from urllib3.exceptions import InsecureRequestWarning

# 忽略 SSL 警告
warnings.simplefilter('ignore', InsecureRequestWarning)

class SitemapCheckerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Sitemap H1 Checker")
        self.root.geometry("800x600")
        self.root.minsize(600, 400)
        
        # 创建主框架
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # URL 输入区域
        url_frame = ttk.Frame(main_frame)
        url_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(url_frame, text="Sitemap URL:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.url_var = tk.StringVar(value="https://demo025.mktdrive.com/sitemap.xml")
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var, width=50)
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # 按钮区域
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.check_button = ttk.Button(button_frame, text="Check H1 Tags", command=self.start_checking)
        self.check_button.pack(side=tk.LEFT, padx=(0, 5))
        
        self.clear_button = ttk.Button(button_frame, text="Clear Results", command=self.clear_results)
        self.clear_button.pack(side=tk.LEFT)
        
        # 进度条
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(main_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(0, 10))
        
        # 结果显示区域
        result_frame = ttk.LabelFrame(main_frame, text="Results")
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD, height=20)
        self.result_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 状态栏
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # 检查标志
        self.is_checking = False
    
    def log(self, message):
        """向结果文本框添加消息"""
        self.result_text.insert(tk.END, message + "\n")
        self.result_text.see(tk.END)  # 自动滚动到底部
    
    def clear_results(self):
        """清空结果文本框"""
        self.result_text.delete(1.0, tk.END)
    
    def start_checking(self):
        """启动检查线程"""
        if self.is_checking:
            messagebox.showinfo("Info", "A check is already in progress.")
            return
        
        sitemap_url = self.url_var.get().strip()
        if not sitemap_url:
            messagebox.showwarning("Warning", "Please enter a sitemap URL.")
            return
        
        # 清空结果并更新UI
        self.clear_results()
        self.is_checking = True
        self.check_button.config(state=tk.DISABLED)
        self.status_var.set("Checking...")
        self.progress_var.set(0)
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_sitemap, args=(sitemap_url,))
        thread.daemon = True
        thread.start()
    
    def check_sitemap(self, sitemap_url):
        """在后台线程中检查站点地图"""
        try:
            self.log(f"Fetching sitemap from: {sitemap_url}")
            
            # 获取 sitemap 中的所有 URL
            urls = self.fetch_sitemap_urls(sitemap_url)
            
            if not urls:
                self.log("No URLs found in the sitemap.")
                self.root.after(0, self.on_check_complete)
                return
            
            self.log(f"Found {len(urls)} URLs in the sitemap.")
            
            # 对每个 URL 进行检查
            for i, url in enumerate(urls):
                self.check_h1_tag(url)
                # 更新进度条
                progress = (i + 1) / len(urls) * 100
                self.root.after(0, lambda p=progress: self.progress_var.set(p))
                self.root.after(0, lambda u=url, p=progress: self.status_var.set(f"Checked {i+1}/{len(urls)}: {u}"))
            
            self.log("Check completed.")
        except Exception as e:
            self.log(f"Error during check: {str(e)}")
        finally:
            self.root.after(0, self.on_check_complete)
    
    def on_check_complete(self):
        """检查完成后更新 UI"""
        self.is_checking = False
        self.check_button.config(state=tk.NORMAL)
        self.status_var.set("Ready")
    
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
                        self.log(f"Found child sitemap: {loc.text}")
                        urls.extend(self.fetch_sitemap_urls(loc.text))
            else:
                # 处理普通的 sitemap 文件，获取每个页面的 URL
                for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                    urls.append(loc.text)

            return urls
        except requests.exceptions.RequestException as e:
            self.log(f"Error fetching sitemap: {e}")
            return []
    
    def check_h1_tag(self, url):
        """检查页面是否有且仅有一个 h1 标签"""
        try:
            response = requests.get(url, verify=False)
            response.raise_for_status()

            # 解析 HTML 内容
            soup = BeautifulSoup(response.text, 'html.parser')

            # 查找所有 h1 标签
            h1_tags = soup.find_all("h1")

            if len(h1_tags) == 1:
                self.root.after(0, lambda: self.log(f"'{url}' has exactly one <h1> tag."))
            elif len(h1_tags) == 0:
                self.root.after(0, lambda: self.log(f"'{url}' has no <h1> tag."))
            else:
                self.root.after(0, lambda: self.log(f"'{url}' has more than one <h1> tag."))

        except requests.exceptions.RequestException as e:
            self.root.after(0, lambda: self.log(f"Error fetching the page {url}: {e}"))

def main():
    root = tk.Tk()
    app = SitemapCheckerApp(root)
    root.mainloop()

if __name__ == "__main__":
    main() 