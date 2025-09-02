import requests
import dns.resolver
from urllib.parse import urlparse
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
import re


class RedirectCheckerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("域名重定向批量检测工具 - 专业SEO版")
        self.root.geometry("1300x850")

        # 输入框和按钮
        self.frame_input = ttk.Frame(self.root)
        self.frame_input.pack(pady=10, fill=tk.X)

        self.label_domains = ttk.Label(self.frame_input, text="待检测域名（每行一个）:")
        self.label_domains.pack(anchor=tk.W)

        self.text_domains = tk.Text(self.frame_input, height=12)
        self.text_domains.pack(fill=tk.X, padx=5)

        self.frame_buttons = ttk.Frame(self.root)
        self.frame_buttons.pack(pady=5)

        self.btn_load = ttk.Button(self.frame_buttons, text="从文件导入", command=self.load_from_file)
        self.btn_load.pack(side=tk.LEFT, padx=5)

        self.btn_clear = ttk.Button(self.frame_buttons, text="清空", command=self.clear_domains)
        self.btn_clear.pack(side=tk.LEFT, padx=5)

        self.btn_start = ttk.Button(self.frame_buttons, text="开始检测", command=self.start_check)
        self.btn_start.pack(side=tk.LEFT, padx=5)

        self.btn_export = ttk.Button(self.frame_buttons, text="导出Excel报告", command=self.export_to_excel)
        self.btn_export.pack(side=tk.LEFT, padx=5)

        # 结果显示表格
        self.frame_results = ttk.Frame(self.root)
        self.frame_results.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = [
            ("域名", 120),
            ("DNS解析", 150),
            ("HTTP状态", 80),
            ("HTTPS状态", 80),
            ("最终URL", 200),
            ("重定向方式", 150),
            ("跳转耗时(秒)", 100),
            ("SEO风险等级", 100),
            ("SEO风险详情", 250),
            ("断言结果", 100)
        ]

        self.tree = ttk.Treeview(self.frame_results, columns=[col[0] for col in columns], show="headings", height=22)

        for col_name, width in columns:
            self.tree.heading(col_name, text=col_name)
            self.tree.column(col_name, width=width, anchor="center")

        scrollbar = ttk.Scrollbar(self.frame_results, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 状态栏
        self.status_var = tk.StringVar()
        self.status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN)
        self.status_bar.pack(fill=tk.X)

        # 存储结果
        self.results = []

    def load_from_file(self):
        """从文件导入域名列表"""
        file_path = filedialog.askopenfilename(
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            title="选择包含域名的文本文件"
        )
        if file_path:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    domains = [line.strip() for line in f if line.strip()]
                    self.text_domains.delete(1.0, tk.END)
                    self.text_domains.insert(tk.END, "\n".join(domains))
                self.status_var.set(f"已从 {file_path} 加载 {len(domains)} 个域名")
            except Exception as e:
                messagebox.showerror("错误", f"读取文件失败: {str(e)}")

    def clear_domains(self):
        """清空域名输入框"""
        self.text_domains.delete(1.0, tk.END)
        self.status_var.set("已清空域名列表")

    def start_check(self):
        """开始检测按钮事件"""
        domains = self.text_domains.get(1.0, tk.END).strip().split("\n")
        if not domains or domains == [""]:
            messagebox.showwarning("警告", "请输入要检测的域名！")
            return

        # 清空旧结果
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.results = []

        # 禁用按钮防止重复点击
        self.btn_start.config(state=tk.DISABLED)
        self.status_var.set(f"正在检测 {len(domains)} 个域名...")

        # 在新线程中执行检测
        threading.Thread(target=self.run_check, args=(domains,), daemon=True).start()

    def run_check(self, domains):
        """执行批量检测"""
        try:
            for domain in domains:
                if not domain.strip():
                    continue

                # 检查DNS
                dns_result = self.check_dns(domain)

                # 检查HTTP/HTTPS
                http_result = self.check_http_redirect(f"http://{domain}")
                https_result = self.check_http_redirect(f"https://{domain}")

                # 分析结果
                analysis = self.analyze_seo_risk(domain, dns_result, http_result, https_result)

                # 存储结果
                result = {
                    "domain": domain,
                    "dns": dns_result,
                    "http": {
                        "final_status": http_result.get("final_status", "Error"),
                        "final_url": http_result.get("final_url", ""),
                        "redirect_chain": http_result.get("redirect_chain", []),
                        "response_time": http_result.get("response_time", 0)
                    },
                    "https": {
                        "final_status": https_result.get("final_status", "Error"),
                        "final_url": https_result.get("final_url", ""),
                        "redirect_chain": https_result.get("redirect_chain", []),
                        "response_time": https_result.get("response_time", 0)
                    },
                    "analysis": analysis
                }
                self.results.append(result)

                # 更新UI
                self.root.after(0, self.update_tree, result)

            self.root.after(0, lambda: self.status_var.set(f"检测完成！共检测 {len(self.results)} 个域名"))
        except Exception as e:
            self.root.after(0, lambda: self.status_var.set(f"检测出错: {str(e)}"))
        finally:
            self.root.after(0, lambda: self.btn_start.config(state=tk.NORMAL))

    def check_http_redirect(self, url, max_redirects=5):
        """增强版重定向检测，支持标准HTTP跳转和前端跳转"""
        try:
            session = requests.Session()
            session.max_redirects = max_redirects
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Cache-Control': 'no-cache',
                'Pragma': 'no-cache'
            }

            # 首次请求检测HTTP重定向
            response = session.get(
                url,
                headers=headers,
                allow_redirects=False,
                timeout=15  # 增加超时时间
            )
            redirect_chain = []
            final_url = response.url

            # 1. 标准HTTP重定向检测
            while response.is_redirect and len(redirect_chain) < max_redirects:
                redirect_url = response.headers['Location']
                if not redirect_url.startswith(('http://', 'https://')):
                    redirect_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}{redirect_url}"

                redirect_chain.append({
                    'status': response.status_code,
                    'from': url,
                    'to': redirect_url,
                    'type': 'HTTP'
                })
                response = session.get(
                    redirect_url,
                    headers=headers,
                    allow_redirects=False,
                    timeout=15
                )
                final_url = response.url
                url = redirect_url

            # 2. 如果没有检测到标准重定向，检查前端跳转
            if response.status_code == 200:
                html = response.text.lower()

                # 2.1 检测meta refresh跳转
                if '<meta http-equiv="refresh"' in html:
                    match = re.search(r'content=["\']\d+;url=(.*?)["\']', html)
                    if match:
                        redirect_url = match.group(1)
                        if not redirect_url.startswith(('http://', 'https://')):
                            redirect_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}{redirect_url}"

                        redirect_chain.append({
                            'status': 'Meta Refresh',
                            'from': url,
                            'to': redirect_url,
                            'type': 'HTML'
                        })
                        final_url = redirect_url

                # 2.2 检测JavaScript跳转
                elif 'window.location' in html or 'location.href' in html:
                    redirect_chain.append({
                        'status': 'JavaScript',
                        'from': url,
                        'to': 'JavaScript Redirection',
                        'type': 'JS'
                    })

            return {
                'final_url': final_url,
                'final_status': response.status_code,
                'redirect_chain': redirect_chain,
                'response_time': round(response.elapsed.total_seconds(), 2)
            }

        except Exception as e:
            return {
                'error': str(e),
                'final_url': '',
                'final_status': 'Error',
                'redirect_chain': [],
                'response_time': 0
            }

    def check_dns(self, domain):
        """DNS解析检查"""
        try:
            resolver = dns.resolver.Resolver()
            resolver.nameservers = ['8.8.8.8', '1.1.1.1']  # 使用Google和Cloudflare的DNS
            resolver.timeout = 5
            resolver.lifetime = 10

            try:
                answers = resolver.resolve(domain, 'CNAME')
                cname = str(answers[0].target).rstrip('.')
                return f"DNS CNAME → {cname}"
            except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
                try:
                    a_records = [str(ip) for ip in resolver.resolve(domain, 'A')]
                    www_a_records = [str(ip) for ip in resolver.resolve(f"www.{domain}", 'A')]
                    if a_records == www_a_records:
                        return "DNS A Record → Same IP as www"
                    return "No DNS Redirection"
                except Exception:
                    return "No DNS Record"
        except Exception as e:
            return f"DNS Error: {str(e)}"

    def analyze_seo_risk(self, domain, dns_result, http_result, https_result):
        """增强版SEO风险分析"""
        http_chain = http_result.get("redirect_chain", [])
        https_chain = https_result.get("redirect_chain", [])
        http_final = http_result.get("final_url", "")
        https_final = https_result.get("final_url", "")
        response_time = max(http_result.get("response_time", 0), https_result.get("response_time", 0))

        # 1. 判断重定向方式
        redirect_types = set()
        risk_details = []

        # DNS层面判断
        if "CNAME → www" in dns_result or "Same IP as www" in dns_result:
            redirect_types.add("DNS重定向")

        # HTTP层面判断
        for step in http_chain + https_chain:
            if step['type'] == 'HTTP':
                redirect_types.add(f"HTTP {step['status']}")
            elif step['type'] == 'HTML':
                redirect_types.add("Meta Refresh")
            elif step['type'] == 'JS':
                redirect_types.add("JavaScript")

        redirect_type = "\n".join(redirect_types) if redirect_types else "无重定向"

        # 2. SEO风险评估
        risk_level = "低风险"

        # 2.1 基础检查
        if not (http_final or https_final):
            risk_level = "高风险"
            risk_details.append("域名无法访问")
        elif any(step['type'] in ['HTML', 'JS'] for step in http_chain + https_chain):
            risk_level = "中风险"
            risk_details.append("使用前端跳转，建议改用服务端301重定向")
        elif any(step['status'] == 302 for step in http_chain + https_chain):
            risk_level = "中风险"
            risk_details.append("使用临时重定向(302)，建议改用301")

        # 2.2 HTTPS检查
        if not https_final.startswith('https://'):
            risk_level = "中风险" if risk_level != "高风险" else risk_level
            risk_details.append("未启用HTTPS")

        # 2.3 规范统一检查
        has_www = any(url.startswith(('http://www.', 'https://www.')) for url in [http_final, https_final])
        no_www = any(url.startswith(('http://', 'https://')) and not url.startswith(('http://www.', 'https://www.'))
                     for url in [http_final, https_final])

        if has_www and no_www:
            risk_level = "高风险"
            risk_details.append("www和非www版本共存")
        elif redirect_type == "无重定向" and (has_www or no_www):
            risk_level = "中风险" if risk_level != "高风险" else risk_level
            risk_details.append("未统一重定向规范")

        # 2.4 性能检查
        if response_time > 3:
            risk_level = "中风险" if risk_level != "高风险" else risk_level
            risk_details.append(f"响应缓慢({response_time}秒)")

        # 3. 断言结果
        effective_redirect = any(
            "www" in step['to'] or "www" in http_final or "www" in https_final
            for step in http_chain + https_chain
        )
        assertion = "成功" if effective_redirect else "失败"

        return {
            "redirect_type": redirect_type,
            "final_url": https_final if https_final else http_final,
            "response_time": response_time,
            "risk_level": risk_level,
            "risk_details": "\n".join(risk_details) if risk_details else "符合最佳实践",
            "assertion": assertion
        }

    def update_tree(self, result):
        """更新表格数据（包含所有检测指标）"""
        analysis = result["analysis"]
        self.tree.insert("", tk.END, values=(
            result["domain"],
            result["dns"],
            result["http"]["final_status"],
            result["https"]["final_status"],
            analysis["final_url"],
            analysis["redirect_type"],
            analysis["response_time"],
            analysis["risk_level"],
            analysis["risk_details"],
            analysis["assertion"]
        ))

    def export_to_excel(self):
        """导出完整Excel报告（保留所有原始数据）"""
        if not self.results:
            messagebox.showwarning("警告", "没有可导出的结果！")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            title="保存检测报告"
        )
        if not file_path:
            return

        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "完整重定向检测报告"

            # 1. 设置标题行
            headers = [
                "域名", "DNS解析", "HTTP状态码", "HTTPS状态码", "最终URL",
                "重定向方式", "跳转耗时(秒)", "SEO风险等级", "SEO风险详情",
                "HTTP重定向链", "HTTPS重定向链", "断言结果"
            ]
            ws.append(headers)

            # 2. 设置标题样式
            header_fill = PatternFill(start_color="FFD700", end_color="FFD700", fill_type="solid")
            header_font = Font(bold=True, color="000000")
            for col in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            # 3. 风险颜色映射
            risk_colors = {
                "高风险": "FF0000",  # 红色
                "中风险": "FFA500",  # 橙色
                "低风险": "92D050"  # 绿色
            }

            # 4. 写入数据
            for result in self.results:
                # 格式化重定向链
                http_chain = "\n".join(
                    f"{step['status']}({step['type']}): {step['from']} → {step['to']}"
                    for step in result["http"]["redirect_chain"]
                )
                https_chain = "\n".join(
                    f"{step['status']}({step['type']}): {step['from']} → {step['to']}"
                    for step in result["https"]["redirect_chain"]
                )

                row = [
                    result["domain"],
                    result["dns"],
                    result["http"]["final_status"],
                    result["http"]["final_url"],
                    result["https"]["final_status"],
                    result["https"]["final_url"],
                    result["analysis"]["redirect_type"],
                    result["analysis"]["response_time"],
                    result["analysis"]["risk_level"],
                    result["analysis"]["risk_details"],
                    http_chain,
                    https_chain,
                    result["analysis"]["assertion"]
                ]
                ws.append(row)

                # 5. 设置风险颜色
                last_row = ws.max_row
                risk_level = ws.cell(row=last_row, column=9).value
                if risk_level in risk_colors:
                    ws.cell(row=last_row, column=9).fill = PatternFill(
                        start_color=risk_colors[risk_level],
                        end_color=risk_colors[risk_level],
                        fill_type="solid"
                    )

            # 6. 调整列宽和自动换行
            for col in ws.columns:
                max_len = max(
                    len(str(cell.value)) if cell.value else 0
                    for cell in col
                )
                adjusted_width = min(max_len + 2, 50)
                ws.column_dimensions[get_column_letter(col[0].column)].width = adjusted_width

                # 设置自动换行
                for cell in col:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")

            # 7. 冻结首行
            ws.freeze_panes = "A2"

            wb.save(file_path)
            messagebox.showinfo("成功", f"完整检测报告已保存到:\n{file_path}")
        except Exception as e:
            messagebox.showerror("错误", f"导出失败: {str(e)}")


if __name__ == "__main__":
    root = tk.Tk()
    app = RedirectCheckerApp(root)
    root.mainloop()