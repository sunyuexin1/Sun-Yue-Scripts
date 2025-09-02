import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox, filedialog
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
import warnings
import ssl
import csv
import os
from urllib3.exceptions import InsecureRequestWarning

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

class SitemapToolsApp:
    def __init__(self, root):
        self.root = root
        self.root.title("站点地图工具集")
        self.root.geometry("900x700")
        self.root.minsize(700, 500)
        
        # 创建主框架
        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 添加说明标签
        info_label = ttk.Label(
            main_frame, 
            text="输入网站的 Sitemap URL，选择要执行的检查类型，然后点击相应的'开始检查'按钮。", 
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
    
    def setup_h1_tab(self):
        """设置 H1 标签检查选项卡的内容"""
        # 按钮区域
        button_frame = ttk.Frame(self.h1_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.h1_check_button = ttk.Button(button_frame, text="开始检查 H1 标签", command=self.start_h1_checking)
        self.h1_check_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.h1_check_button, "检查 Sitemap 中所有页面的 H1 标签")
        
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
        self.h1_log("请输入网站的 Sitemap URL 并点击'开始检查 H1 标签'按钮")
        self.h1_log("工具将检查 Sitemap 中的所有页面是否有且仅有一个 H1 标签")
    
    def setup_nofollow_tab(self):
        """设置 Nofollow 检查选项卡的内容"""
        # 按钮区域
        button_frame = ttk.Frame(self.nofollow_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.nofollow_check_button = ttk.Button(button_frame, text="开始检查外链 Nofollow", command=self.start_nofollow_checking)
        self.nofollow_check_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.nofollow_check_button, "检查 Sitemap 中所有页面的外部链接是否添加了 nofollow 属性")
        
        self.nofollow_clear_button = ttk.Button(button_frame, text="清空结果", command=self.clear_nofollow_results)
        self.nofollow_clear_button.pack(side=tk.LEFT, padx=(0, 5))
        self.create_tooltip(self.nofollow_clear_button, "清空结果区域")
        
        # 使用 tk.Button 代替 ttk.Button，以便自定义样式
        self.nofollow_export_button = ttk.Button(button_frame, text="导出结果", command=self.export_h1_results)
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
        self.nofollow_log("请输入网站的 Sitemap URL 并点击'开始检查外链 Nofollow'按钮")
        self.nofollow_log("工具将检查 Sitemap 中的所有页面，并验证外部链接是否添加了 nofollow 属性")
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
        
        sitemap_url = self.url_var.get().strip()
        if not sitemap_url:
            messagebox.showwarning("警告", "请输入 Sitemap URL。")
            return
        
        # 清空结果并更新UI
        self.clear_h1_results()
        self.is_checking_h1 = True
        self.h1_check_button.config(state=tk.DISABLED)
        self.status_var.set("检查 H1 标签中...")
        self.h1_progress_var.set(0)
        
        self.h1_log(f"开始检查 H1 标签: {sitemap_url}")
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_h1_tags, args=(sitemap_url,))
        thread.daemon = True
        thread.start()
    
    def check_h1_tags(self, sitemap_url):
        """在后台线程中检查 H1 标签"""
        try:
            self.h1_log(f"Fetching sitemap from: {sitemap_url}")
            
            # 获取 sitemap 中的所有 URL
            urls = self.fetch_sitemap_urls_h1(sitemap_url)
            
            if not urls:
                self.h1_log("No URLs found in the sitemap.")
                self.root.after(0, self.on_h1_check_complete)
                return
            
            self.h1_log(f"Found {len(urls)} URLs in the sitemap.")
            
            # 对每个 URL 进行检查
            for i, url in enumerate(urls):
                self.check_h1_tag(url)
                # 更新进度条
                progress = (i + 1) / len(urls) * 100
                self.root.after(0, lambda p=progress: self.h1_progress_var.set(p))
                self.root.after(0, lambda u=url, p=progress: self.status_var.set(f"Checked {i+1}/{len(urls)}: {u}"))
            
            self.h1_log("Check completed.")
        except Exception as e:
            self.h1_log(f"Error during check: {str(e)}")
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
                'h1_html': [],  # 新增：存储 H1 标签的 HTML 代码
                'status': 'success'
            }
            
            # 获取 H1 标签内容和 HTML 代码
            for h1 in h1_tags:
                result_item['h1_content'].append(h1.get_text(strip=True))
                result_item['h1_html'].append(str(h1))  # 新增：获取 H1 标签的 HTML 代码
            
            # 将结果添加到结果列表
            self.h1_results.append(result_item)

            if len(h1_tags) == 1:
                h1_content = h1_tags[0].get_text(strip=True)
                h1_html = str(h1_tags[0])  # 获取 H1 标签的 HTML 代码
                self.root.after(0, lambda: self.h1_log(f"'{url}' has exactly one <h1> tag:"))
                self.root.after(0, lambda: self.h1_log(f"  内容: '{h1_content}'"))
                self.root.after(0, lambda: self.h1_log(f"  HTML: {h1_html}"))
            elif len(h1_tags) == 0:
                self.root.after(0, lambda: self.h1_log(f"'{url}' has no <h1> tag."))
            else:
                h1_contents = [h1.get_text(strip=True) for h1 in h1_tags]
                h1_htmls = [str(h1) for h1 in h1_tags]  # 获取所有 H1 标签的 HTML 代码
                self.root.after(0, lambda: self.h1_log(f"'{url}' has {len(h1_tags)} <h1> tags:"))
                for i, (content, html) in enumerate(zip(h1_contents, h1_htmls)):
                    self.root.after(0, lambda i=i, c=content, h=html: self.h1_log(f"  {i+1}. 内容: '{c}'"))
                    self.root.after(0, lambda i=i, h=html: self.h1_log(f"     HTML: {h}"))

        except requests.exceptions.SSLError as e:
            self.root.after(0, lambda: self.h1_log(f"SSL error for {url}: {e}"))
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
                    'h1_html': [],  # 新增：存储 H1 标签的 HTML 代码
                    'status': 'success (retry)'
                }
                
                # 获取 H1 标签内容和 HTML 代码
                for h1 in h1_tags:
                    result_item['h1_content'].append(h1.get_text(strip=True))
                    result_item['h1_html'].append(str(h1))  # 新增：获取 H1 标签的 HTML 代码
                
                # 将结果添加到结果列表
                self.h1_results.append(result_item)
                
                if len(h1_tags) == 1:
                    h1_content = h1_tags[0].get_text(strip=True)
                    h1_html = str(h1_tags[0])  # 获取 H1 标签的 HTML 代码
                    self.root.after(0, lambda: self.h1_log(f"'{url}' has exactly one <h1> tag: (retry successful)"))
                    self.root.after(0, lambda: self.h1_log(f"  内容: '{h1_content}'"))
                    self.root.after(0, lambda: self.h1_log(f"  HTML: {h1_html}"))
                elif len(h1_tags) == 0:
                    self.root.after(0, lambda: self.h1_log(f"'{url}' has no <h1> tag. (retry successful)"))
                else:
                    h1_contents = [h1.get_text(strip=True) for h1 in h1_tags]
                    h1_htmls = [str(h1) for h1 in h1_tags]  # 获取所有 H1 标签的 HTML 代码
                    self.root.after(0, lambda: self.h1_log(f"'{url}' has {len(h1_tags)} <h1> tags: (retry successful)"))
                    for i, (content, html) in enumerate(zip(h1_contents, h1_htmls)):
                        self.root.after(0, lambda i=i, c=content, h=html: self.h1_log(f"  {i+1}. 内容: '{c}'"))
                        self.root.after(0, lambda i=i, h=html: self.h1_log(f"     HTML: {h}"))
            except Exception as retry_e:
                self.root.after(0, lambda: self.h1_log(f"Retry also failed for {url}: {retry_e}"))
                # 记录失败的结果
                self.h1_results.append({
                    'url': url,
                    'h1_count': 0,
                    'h1_content': [],
                    'h1_html': [],  # 新增：存储 H1 标签的 HTML 代码（空列表）
                    'status': f'error: {retry_e}'
                })
        except requests.exceptions.RequestException as e:
            self.root.after(0, lambda: self.h1_log(f"Error fetching the page {url}: {e}"))
            # 记录失败的结果
            self.h1_results.append({
                'url': url,
                'h1_count': 0,
                'h1_content': [],
                'h1_html': [],  # 新增：存储 H1 标签的 HTML 代码（空列表）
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
        
        sitemap_url = self.url_var.get().strip()
        if not sitemap_url:
            messagebox.showwarning("警告", "请输入 Sitemap URL。")
            return
        
        # 清空结果并更新UI
        self.clear_nofollow_results()
        self.is_checking_nofollow = True
        self.nofollow_check_button.config(state=tk.DISABLED)
        self.status_var.set("检查外链 Nofollow 中...")
        self.nofollow_progress_var.set(0)
        
        self.nofollow_log(f"开始检查外链 Nofollow: {sitemap_url}")
        
        # 启动检查线程
        thread = threading.Thread(target=self.check_nofollow, args=(sitemap_url,))
        thread.daemon = True
        thread.start()
    
    def check_nofollow(self, sitemap_url):
        """在后台线程中检查外部链接的 nofollow 属性"""
        try:
            self.nofollow_log(f"正在获取站点地图: {sitemap_url}")
            
            # 获取 sitemap 中的所有 URL
            urls = self.fetch_sitemap_urls(sitemap_url, self.nofollow_log)
            
            if not urls:
                self.nofollow_log("站点地图中未找到 URL。")
                self.root.after(0, self.on_nofollow_check_complete)
                return
            
            self.nofollow_log(f"在站点地图中找到 {len(urls)} 个 URL。")
            
            # 对每个 URL 进行检查
            for i, url in enumerate(urls):
                self.check_links(url)
                # 更新进度条
                progress = (i + 1) / len(urls) * 100
                self.root.after(0, lambda p=progress: self.nofollow_progress_var.set(p))
                self.root.after(0, lambda u=url, p=progress: self.status_var.set(f"已检查外链 Nofollow {i+1}/{len(urls)}: {u}"))
            
            self.nofollow_log("外链 Nofollow 检查完成。")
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
    
    # 共享方法
    def fetch_sitemap_urls(self, sitemap_url, log_func):
        """递归获取 sitemap.xml 中的所有 URL"""
        try:
            # 使用带重试机制的请求函数
            log_func(f"正在获取站点地图 (使用重试机制): {sitemap_url}")
            response = get_with_retry(sitemap_url)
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
                        log_func(f"找到子站点地图: {loc.text}")
                        try:
                            urls.extend(self.fetch_sitemap_urls(loc.text, log_func))
                        except requests.exceptions.RequestException as e:
                            log_func(f"获取子站点地图时出错: {loc.text}, 错误: {e}")
                            # 继续处理其他子站点地图
                            continue
            else:
                # 处理普通的 sitemap 文件，获取每个页面的 URL
                for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                    urls.append(loc.text)

            return urls
        except requests.exceptions.SSLError as e:
            log_func(f"SSL连接错误 ({sitemap_url}): {e}")
            log_func("尝试使用不同的SSL配置重试...")
            try:
                # 尝试使用不同的SSL配置
                session = requests.Session()
                response = session.get(sitemap_url, verify=False, timeout=30)
                response.raise_for_status()
                
                # 解析 sitemap XML
                root = ET.fromstring(response.text)
                urls = []
                
                # 处理XML (与上面相同的逻辑)
                if root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}sitemapindex":
                    for sitemap in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}sitemap"):
                        loc = sitemap.find("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
                        if loc is not None:
                            log_func(f"找到子站点地图: {loc.text}")
                            try:
                                urls.extend(self.fetch_sitemap_urls(loc.text, log_func))
                            except Exception as e:
                                log_func(f"获取子站点地图时出错: {loc.text}, 错误: {e}")
                                continue
                else:
                    for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                        urls.append(loc.text)
                
                return urls
            except Exception as e:
                log_func(f"重试失败，站点地图获取错误: {e}")
                return []
        except requests.exceptions.RequestException as e:
            log_func(f"获取站点地图时出错: {e}")
            return []
        except ET.ParseError as e:
            log_func(f"解析XML时出错: {e}")
            return []
        except Exception as e:
            log_func(f"未知错误: {e}")
            return []

    # 添加从 sitemap_checker_gui.py 复制的函数
    def fetch_sitemap_urls_h1(self, sitemap_url):
        """递归获取 sitemap.xml 中的所有 URL (与原始 sitemap_checker_gui.py 保持一致)"""
        try:
            # 使用带重试机制的请求函数
            self.h1_log(f"Fetching sitemap (with retry mechanism): {sitemap_url}")
            response = get_with_retry(sitemap_url)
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
                        self.h1_log(f"Found child sitemap: {loc.text}")
                        try:
                            urls.extend(self.fetch_sitemap_urls_h1(loc.text))
                        except requests.exceptions.RequestException as e:
                            self.h1_log(f"Error fetching child sitemap: {loc.text}, Error: {e}")
                            # 继续处理其他子站点地图
                            continue
            else:
                # 处理普通的 sitemap 文件，获取每个页面的 URL
                for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                    urls.append(loc.text)

            return urls
        except requests.exceptions.SSLError as e:
            self.h1_log(f"SSL connection error ({sitemap_url}): {e}")
            self.h1_log("Trying with different SSL configuration...")
            try:
                # 尝试使用不同的SSL配置
                session = requests.Session()
                response = session.get(sitemap_url, verify=False, timeout=30)
                response.raise_for_status()
                
                # 解析 sitemap XML
                root = ET.fromstring(response.text)
                urls = []
                
                # 处理XML (与上面相同的逻辑)
                if root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}sitemapindex":
                    for sitemap in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}sitemap"):
                        loc = sitemap.find("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
                        if loc is not None:
                            self.h1_log(f"Found child sitemap: {loc.text}")
                            try:
                                urls.extend(self.fetch_sitemap_urls_h1(loc.text))
                            except Exception as e:
                                self.h1_log(f"Error fetching child sitemap: {loc.text}, Error: {e}")
                                continue
                else:
                    for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                        urls.append(loc.text)
                
                return urls
            except Exception as e:
                self.h1_log(f"Retry failed, sitemap fetch error: {e}")
                return []
        except requests.exceptions.RequestException as e:
            self.h1_log(f"Error fetching sitemap: {e}")
            return []
        except ET.ParseError as e:
            self.h1_log(f"XML parsing error: {e}")
            return []
        except Exception as e:
            self.h1_log(f"Unknown error: {e}")
            return []

def main():
    root = tk.Tk()
    app = SitemapToolsApp(root)
    root.mainloop()

if __name__ == "__main__":
    main() 