"""
测试 Sitemap Tools 中外链 Nofollow 导出功能是否正常工作

使用方法：
1. 运行 SitemapTools.exe
2. 输入一个包含外部链接的网站的 Sitemap URL
3. 点击"开始检查外链 Nofollow"按钮
4. 检查完成后，点击"导出结果"按钮
5. 选择保存位置，点击"保存"
6. 验证导出的 CSV 文件是否包含所有外链信息
"""

import tkinter as tk
import os
from sitemap_tools import SitemapToolsApp

def main():
    # 创建主窗口
    root = tk.Tk()
    root.title("测试外链 Nofollow 导出功能")
    
    # 创建应用实例
    app = SitemapToolsApp(root)
    
    # # 显示测试说明
    # label = tk.Label(
    #     root, 
    #     text="测试外链 Nofollow 导出功能\n\n"
    #          "1. 在输入框中输入一个包含外部链接的网站的 Sitemap URL\n"
    #          "2. 选择\"外链 Nofollow 检查\"选项卡\n"
    #          "3. 点击\"开始检查外链 Nofollow\"按钮\n"
    #          "4. 检查完成后，点击绿色的\"导出结果\"按钮\n"
    #          "5. 选择保存位置，点击\"保存\"\n"
    #          "6. 验证导出的 CSV 文件是否包含所有外链信息",
    #     justify=tk.LEFT,
    #     padx=10,
    #     pady=10
    # )
    # label.pack(side=tk.TOP, fill=tk.X)
    
    # 主循环
    root.mainloop()

if __name__ == "__main__":
    main() 