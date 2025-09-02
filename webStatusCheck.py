import requests
import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog
import threading
import time
from datetime import datetime
from typing import Optional, List, Dict, Any
import os
import json
import hmac
import hashlib
import base64
import urllib.parse

class WebChecker:
    """网页状态检测类"""
    
    def __init__(self):
        self.is_running = False
        self.timer: Optional[threading.Timer] = None
    
    def check_website(self, url: str) -> Dict[str, Any]:
        """检查网页状态并返回状态码"""
        try:
            response = requests.get(url, timeout=10)
            return {
                'url': url,
                'status_code': response.status_code,
                'success': response.ok,
                'message': f"状态码: {response.status_code}"
            }
        except requests.exceptions.RequestException as e:
            return {
                'url': url,
                'status_code': 0,
                'success': False,
                'message': f"错误: {str(e)}"
            }
    
    def check_websites(self, urls: List[str]) -> List[Dict[str, Any]]:
        """批量检查多个网页状态"""
        results = []
        for url in urls:
            if url.strip():  # 跳过空行
                results.append(self.check_website(url.strip()))
        return results

class WebCheckerApp:
    """网页状态检测应用"""
    access_token = "806919e4382363351319b316a05008f913c169f5e22d5ff97fd7260fa79b0e45"
    secret = "SEC0ad2f899b71a379b1749fd133a4d3fbd3a52847f470211ced1417f8b1d22da82"
    
    def __init__(self, root):
        self.root = root
        self.root.title("网页状态检测工具")
        self.root.geometry("700x500")
        
        self.checker = WebChecker()
        self.check_interval = 10 * 60  # 10分钟，单位秒
        self.current_results = []  # 存储最近一次检测结果
        
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI界面"""
        # 创建主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # URL输入区域
        url_frame = ttk.LabelFrame(main_frame, text="URL输入（每行一个网址）")
        url_frame.pack(fill=tk.BOTH, pady=5, expand=True)
        
        # 多行文本框用于输入多个URL
        self.url_text = scrolledtext.ScrolledText(url_frame, height=6, wrap=tk.WORD)
        self.url_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 文件操作按钮
        file_frame = ttk.Frame(main_frame)
        file_frame.pack(fill=tk.X, pady=5)
        
        self.import_btn = ttk.Button(file_frame, text="导入URL文件", command=self.import_urls)
        self.import_btn.pack(side=tk.LEFT, padx=5)
        
        self.export_btn = ttk.Button(file_frame, text="导出结果", command=self.export_results)
        self.export_btn.pack(side=tk.LEFT, padx=5)
        
        # 检测控制按钮
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=5)
        
        self.start_btn = ttk.Button(btn_frame, text="开始检测", command=self.start_checking)
        self.start_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = ttk.Button(btn_frame, text="停止检测", command=self.stop_checking, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)
        
        # 状态显示区域
        log_frame = ttk.LabelFrame(main_frame, text="检测日志")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.log_area = scrolledtext.ScrolledText(log_frame, height=10, wrap=tk.WORD)
        self.log_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.log_area.config(state=tk.DISABLED)
        
        # 状态栏
        self.status_var = tk.StringVar()
        self.status_var.set("准备就绪")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    def log_message(self, message):
        """向日志区域添加消息"""
        self.log_area.config(state=tk.NORMAL)
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.log_area.insert(tk.END, f"[{current_time}] {message}\n")
        self.log_area.see(tk.END)
        self.log_area.config(state=tk.DISABLED)
    
    def get_urls(self) -> List[str]:
        """从文本框获取所有URL"""
        text = self.url_text.get("1.0", tk.END)
        return [line.strip() for line in text.splitlines() if line.strip()]
    
    def check_websites(self):
        """检查多个网站状态并更新界面"""
        urls = self.get_urls()
        
        if not urls:
            self.log_message("错误：请输入至少一个有效的网址")
            self.stop_checking()
            return
        
        # 更新状态
        self.status_var.set(f"正在检查 {len(urls)} 个网址...")
        self.root.update_idletasks()
        
        # 执行批量检查
        self.log_message(f"开始批量检查 {len(urls)} 个网址...")
        results = self.checker.check_websites(urls)
        self.current_results = results
        
        # 统计成功和失败数量
        success_count = sum(1 for r in results if r['success'])
        
        # 记录结果
        self.log_message(f"检查完成: {success_count}/{len(results)} 个网址可访问")
        
        for result in results:
            url = result['url']
            if result['success']:
                message = f"✓ {url} - 可访问，状态码: {result['status_code']}"
            else:
                message = f"✗ {url} - 不可访问，{result['message']}"
                # 调用钉钉报警
                self.send_dingtalk_alert(url, result['message'])
            self.log_message(message)
        
        # 更新状态栏
        self.status_var.set(f"上次检查: {datetime.now().strftime('%H:%M:%S')} - 成功: {success_count}/{len(results)}")
        
        # 如果检测仍在运行，设置下一次检测
        if self.checker.is_running:
            self.checker.timer = threading.Timer(self.check_interval, self.check_websites)
            self.checker.timer.daemon = True
            self.checker.timer.start()
    
    def start_checking(self):
        """开始定期检测"""
        if not self.checker.is_running:
            self.checker.is_running = True
            self.log_message(f"开始批量检测，间隔: {self.check_interval//60} 分钟")
            
            # 立即执行一次检测
            self.check_websites()
            
            # 更新按钮状态
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
    
    def stop_checking(self):
        """停止定期检测"""
        if self.checker.is_running:
            self.checker.is_running = False
            
            # 取消定时器
            if self.checker.timer:
                self.checker.timer.cancel()
            
            self.log_message("停止检测")
            
            # 更新按钮状态
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.status_var.set("检测已停止")
    
    def import_urls(self):
        """从文件导入URL列表"""
        file_path = filedialog.askopenfilename(
            title="选择URL列表文件",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
        )
        
        if not file_path:
            return
        
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                urls = file.read()
                # 清空当前内容并插入导入的URL
                self.url_text.delete("1.0", tk.END)
                self.url_text.insert(tk.END, urls)
            
            url_count = len(self.get_urls())
            self.log_message(f"已从文件导入 {url_count} 个网址")
        except Exception as e:
            self.log_message(f"导入失败: {str(e)}")
    
    def export_results(self):
        """导出检测结果到文件"""
        if not self.current_results:
            self.log_message("没有可导出的检测结果")
            return
        
        file_path = filedialog.asksaveasfilename(
            title="保存检测结果",
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
        )
        
        if not file_path:
            return
        
        try:
            with open(file_path, 'w', encoding='utf-8') as file:
                file.write(f"网页状态检测报告 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                file.write(f"共检测 {len(self.current_results)} 个网址\n\n")
                
                for result in self.current_results:
                    status = "可访问" if result['success'] else "不可访问"
                    file.write(f"URL: {result['url']}\n")
                    file.write(f"状态: {status}\n")
                    file.write(f"状态码: {result['status_code']}\n")
                    file.write(f"信息: {result['message']}\n\n")
            
            self.log_message(f"检测结果已导出到: {os.path.basename(file_path)}")
        except Exception as e:
            self.log_message(f"导出失败: {str(e)}")

    def generate_dingtalk_signature(self, secret):
        """生成钉钉签名，返回(timestamp, sign)"""
        try:
            timestamp = str(round(time.time() * 1000))
            string_to_sign = f'{timestamp}\n{secret}'
            hmac_code = hmac.new(secret.encode('utf-8'), string_to_sign.encode('utf-8'), digestmod=hashlib.sha256).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
            return timestamp, sign
        except Exception as e:
            self.log_message(f"钉钉签名生成异常：{str(e)}")
            return None, None

    def send_dingtalk_alert(self, url, error_message):
        """向钉钉机器人发送报警消息"""
        headers = {'Content-Type': 'application/json'}
        content = f"自动报警：检测到网址不可访问\nURL: {url}\n错误信息: {error_message}"
        data = {
            "msgtype": "text",
            "text": {"content": content}
        }
        timestamp, sign = self.generate_dingtalk_signature(self.secret)
        if not timestamp or not sign:
            self.log_message("钉钉报警跳过：签名生成失败")
            return
        webhook = f"https://oapi.dingtalk.com/robot/send?access_token={self.access_token}&timestamp={timestamp}&sign={sign}"
        try:
            response = requests.post(url=webhook, headers=headers, data=json.dumps(data), timeout=10)
            if response.status_code == 200:
                self.log_message(f"已向钉钉报警：{url}")
            else:
                self.log_message(f"钉钉报警失败（HTTP {response.status_code}）：{response.text}")
        except Exception as e:
            self.log_message(f"钉钉报警异常：{str(e)}")

def main():
    """主函数"""
    root = tk.Tk()
    app = WebCheckerApp(root)
    root.protocol("WM_DELETE_WINDOW", lambda: (app.stop_checking(), root.destroy()))
    root.mainloop()

if __name__ == "__main__":
    main() 