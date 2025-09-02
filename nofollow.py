import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse
import warnings
from urllib3.exceptions import InsecureRequestWarning  # 导入 InsecureRequestWarning

# 忽略 SSL 警告
warnings.simplefilter('ignore', InsecureRequestWarning)

def fetch_sitemap_urls(sitemap_url):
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
                    urls.extend(fetch_sitemap_urls(loc.text))
        else:
            # 处理普通的 sitemap 文件，获取每个页面的 URL
            for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                urls.append(loc.text)

        return urls
    except requests.exceptions.RequestException as e:
        print(f"Error fetching sitemap: {e}")
        return []

def check_links(url):
    """检查页面中的所有 a 标签的链接，判断外部链接是否有 rel='nofollow'"""
    try:
        response = requests.get(url, verify=False)
        response.raise_for_status()

        # 解析 HTML 内容
        soup = BeautifulSoup(response.text, 'html.parser')

        # 获取页面的域名
        domain = urlparse(url).netloc

        # 查找所有 a 标签
        for a_tag in soup.find_all('a', href=True):
            href = a_tag['href']
            parsed_href = urlparse(href)

            # 如果 href 的域名与当前页面的域名不同
            if parsed_href.netloc and parsed_href.netloc != domain:
                # 检查 rel 属性中是否包含 nofollow
                rel = a_tag.get('rel', [])
                if 'nofollow' not in rel:
                    print(f"External link '{href}' from '{url}' does not have rel='nofollow'.")
                else:
                    print(f"External link '{href}' from '{url}' has rel='nofollow'.")
    
    except requests.exceptions.RequestException as e:
        print(f"Error fetching the page {url}: {e}")

def main():
    sitemap_url = "https://demo025.mktdrive.com/sitemap.xml"
    
    # 获取 sitemap 中的所有 URL
    urls = fetch_sitemap_urls(sitemap_url)
    
    if not urls:
        print("No URLs found in the sitemap.")
        return
    
    # 对每个 URL 进行检查
    for url in urls:
        check_links(url)

if __name__ == "__main__":
    main()
