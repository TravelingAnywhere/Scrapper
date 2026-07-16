"""
Comprehensive Web Scraping Tool
Scrapes any website with support for various content types and extraction methods
"""

import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import json
import csv
import time
import logging
from typing import List, Dict, Optional, Union
from urllib.parse import urljoin, urlparse
from datetime import datetime
import pandas as pd
from lxml import html
import re

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class WebScraper:
    """
    Universal web scraper for extracting data from any website
    """
    
    def __init__(self, timeout: int = 10, retries: int = 3):
        """
        Initialize the web scraper
        
        Args:
            timeout: Request timeout in seconds
            retries: Number of retries for failed requests
        """
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.driver = None
        
    def set_headers(self, headers: Dict[str, str]):
        """Set custom headers for requests"""
        self.session.headers.update(headers)
        
    def fetch_page(self, url: str, use_selenium: bool = False) -> Optional[str]:
        """
        Fetch a webpage with retry logic
        
        Args:
            url: URL to fetch
            use_selenium: Use Selenium for JavaScript-heavy sites
            
        Returns:
            HTML content or None if failed
        """
        if use_selenium:
            return self._fetch_with_selenium(url)
        
        for attempt in range(self.retries):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.raise_for_status()
                logger.info(f"Successfully fetched: {url}")
                return response.text
            except requests.RequestException as e:
                logger.warning(f"Attempt {attempt + 1}/{self.retries} failed for {url}: {e}")
                if attempt < self.retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
        
        logger.error(f"Failed to fetch {url} after {self.retries} retries")
        return None
    
    def _fetch_with_selenium(self, url: str) -> Optional[str]:
        """Fetch page using Selenium for JavaScript rendering"""
        try:
            if not self.driver:
                options = webdriver.ChromeOptions()
                options.add_argument('--headless')
                options.add_argument('--no-sandbox')
                options.add_argument('--disable-dev-shm-usage')
                self.driver = webdriver.Chrome(
                    service=Service(ChromeDriverManager().install()),
                    options=options
                )
            
            self.driver.get(url)
            WebDriverWait(self.driver, self.timeout).until(
                EC.presence_of_all_elements_located((By.TAG_NAME, "body"))
            )
            logger.info(f"Successfully fetched with Selenium: {url}")
            return self.driver.page_source
        except Exception as e:
            logger.error(f"Selenium fetch failed for {url}: {e}")
            return None
    
    def parse_html(self, html_content: str) -> BeautifulSoup:
        """Parse HTML content"""
        return BeautifulSoup(html_content, 'html.parser')
    
    def extract_text(self, html_content: str) -> str:
        """Extract all text from HTML"""
        soup = self.parse_html(html_content)
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        text = soup.get_text()
        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        text = '\n'.join(line for line in lines if line)
        return text
    
    def extract_links(self, url: str, html_content: str) -> List[str]:
        """Extract all links from a page"""
        soup = self.parse_html(html_content)
        links = []
        for link in soup.find_all('a', href=True):
            absolute_url = urljoin(url, link['href'])
            links.append(absolute_url)
        logger.info(f"Extracted {len(links)} links from {url}")
        return links
    
    def extract_by_css(self, html_content: str, selector: str) -> List[str]:
        """
        Extract content using CSS selectors
        
        Args:
            html_content: HTML content to parse
            selector: CSS selector
            
        Returns:
            List of extracted content
        """
        soup = self.parse_html(html_content)
        elements = soup.select(selector)
        return [elem.get_text(strip=True) for elem in elements]
    
    def extract_by_xpath(self, html_content: str, xpath: str) -> List[str]:
        """
        Extract content using XPath
        
        Args:
            html_content: HTML content to parse
            xpath: XPath expression
            
        Returns:
            List of extracted content
        """
        tree = html.fromstring(html_content)
        elements = tree.xpath(xpath)
        return [elem.text_content() if hasattr(elem, 'text_content') else str(elem) 
                for elem in elements]
    
    def extract_tables(self, html_content: str) -> List[List[Dict]]:
        """Extract all tables from HTML"""
        soup = self.parse_html(html_content)
        tables = []
        
        for table in soup.find_all('table'):
            headers = []
            rows = []
            
            # Extract headers
            for th in table.find_all('th'):
                headers.append(th.get_text(strip=True))
            
            # Extract rows
            for tr in table.find_all('tr')[1:]:  # Skip header row
                cells = [td.get_text(strip=True) for td in tr.find_all('td')]
                if cells:
                    row = dict(zip(headers, cells)) if headers else {f"col_{i}": cell for i, cell in enumerate(cells)}
                    rows.append(row)
            
            if rows:
                tables.append(rows)
        
        logger.info(f"Extracted {len(tables)} tables")
        return tables
    
    def extract_images(self, url: str, html_content: str) -> List[Dict]:
        """Extract all images from a page"""
        soup = self.parse_html(html_content)
        images = []
        
        for img in soup.find_all('img'):
            img_url = urljoin(url, img.get('src', ''))
            images.append({
                'url': img_url,
                'alt': img.get('alt', ''),
                'title': img.get('title', '')
            })
        
        logger.info(f"Extracted {len(images)} images")
        return images
    
    def extract_metadata(self, html_content: str) -> Dict:
        """Extract metadata (title, description, keywords, etc.)"""
        soup = self.parse_html(html_content)
        metadata = {}
        
        # Title
        title_tag = soup.find('title')
        metadata['title'] = title_tag.get_text() if title_tag else None
        
        # Meta tags
        for meta in soup.find_all('meta'):
            name = meta.get('name', meta.get('property', ''))
            content = meta.get('content', '')
            if name:
                metadata[name] = content
        
        logger.info("Extracted metadata")
        return metadata
    
    def extract_structured_data(self, html_content: str) -> List[Dict]:
        """Extract JSON-LD structured data"""
        soup = self.parse_html(html_content)
        data = []
        
        for script in soup.find_all('script', type='application/ld+json'):
            try:
                json_data = json.loads(script.string)
                data.append(json_data)
            except json.JSONDecodeError:
                logger.warning("Failed to parse JSON-LD data")
        
        logger.info(f"Extracted {len(data)} structured data blocks")
        return data
    
    def scrape_site(self, start_url: str, max_pages: int = 10, 
                   css_selector: Optional[str] = None,
                   follow_links: bool = False) -> List[Dict]:
        """
        Scrape multiple pages from a website
        
        Args:
            start_url: Starting URL
            max_pages: Maximum pages to scrape
            css_selector: CSS selector for content extraction
            follow_links: Whether to follow links
            
        Returns:
            List of scraped data
        """
        results = []
        visited = set()
        to_visit = [start_url]
        
        while to_visit and len(visited) < max_pages:
            current_url = to_visit.pop(0)
            
            if current_url in visited:
                continue
            
            visited.add(current_url)
            logger.info(f"Scraping {current_url} ({len(visited)}/{max_pages})")
            
            html_content = self.fetch_page(current_url)
            if not html_content:
                continue
            
            # Extract content
            page_data = {
                'url': current_url,
                'timestamp': datetime.now().isoformat(),
                'content': None,
                'metadata': self.extract_metadata(html_content)
            }
            
            if css_selector:
                page_data['content'] = self.extract_by_css(html_content, css_selector)
            else:
                page_data['content'] = self.extract_text(html_content)[:500]  # First 500 chars
            
            results.append(page_data)
            
            # Find new links to visit
            if follow_links:
                links = self.extract_links(current_url, html_content)
                domain = urlparse(start_url).netloc
                for link in links:
                    if (urlparse(link).netloc == domain and 
                        link not in visited and 
                        len(to_visit) < max_pages - len(visited)):
                        to_visit.append(link)
            
            time.sleep(1)  # Be respectful
        
        return results
    
    def save_to_json(self, data: Union[List, Dict], filename: str):
        """Save data to JSON file"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"Data saved to {filename}")
        except Exception as e:
            logger.error(f"Failed to save JSON: {e}")
    
    def save_to_csv(self, data: List[Dict], filename: str, fieldnames: Optional[List[str]] = None):
        """Save data to CSV file"""
        try:
            if not data:
                logger.warning("No data to save")
                return
            
            if not fieldnames:
                fieldnames = list(data[0].keys())
            
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(data)
            
            logger.info(f"Data saved to {filename}")
        except Exception as e:
            logger.error(f"Failed to save CSV: {e}")
    
    def save_to_excel(self, data: List[Dict], filename: str):
        """Save data to Excel file"""
        try:
            df = pd.DataFrame(data)
            df.to_excel(filename, index=False)
            logger.info(f"Data saved to {filename}")
        except Exception as e:
            logger.error(f"Failed to save Excel: {e}")
    
    def close(self):
        """Close Selenium driver if open"""
        if self.driver:
            self.driver.quit()
            logger.info("Selenium driver closed")


class AdvancedScraper(WebScraper):
    """Advanced scraper with additional features"""
    
    def scrape_with_pagination(self, base_url: str, pagination_pattern: str,
                              page_start: int = 1, page_end: int = 5) -> List[Dict]:
        """
        Scrape multiple pages with pagination
        
        Args:
            base_url: Base URL
            pagination_pattern: URL pattern with {page} placeholder
            page_start: Starting page number
            page_end: Ending page number
            
        Returns:
            List of scraped data
        """
        results = []
        
        for page_num in range(page_start, page_end + 1):
            url = pagination_pattern.format(page=page_num)
            logger.info(f"Scraping page {page_num}: {url}")
            
            html_content = self.fetch_page(url)
            if not html_content:
                continue
            
            results.append({
                'page': page_num,
                'url': url,
                'content': self.extract_text(html_content)[:500],
                'timestamp': datetime.now().isoformat()
            })
            
            time.sleep(1)
        
        return results
    
    def scrape_with_search(self, base_url: str, search_queries: List[str],
                          search_param: str = 'q') -> List[Dict]:
        """
        Scrape search results for multiple queries
        
        Args:
            base_url: Base search URL
            search_queries: List of search terms
            search_param: URL parameter name for search
            
        Returns:
            List of search results
        """
        results = []
        
        for query in search_queries:
            url = f"{base_url}?{search_param}={query}"
            logger.info(f"Searching for: {query}")
            
            html_content = self.fetch_page(url)
            if not html_content:
                continue
            
            results.append({
                'query': query,
                'url': url,
                'content': self.extract_text(html_content)[:500],
                'timestamp': datetime.now().isoformat()
            })
            
            time.sleep(1)
        
        return results


# Example usage and helper functions
def scrape_website(url: str, output_format: str = 'json', 
                   css_selector: Optional[str] = None,
                   use_selenium: bool = False) -> Dict:
    """
    Quick function to scrape a website
    
    Args:
        url: Website URL
        output_format: 'json', 'csv', or 'excel'
        css_selector: Optional CSS selector for specific content
        use_selenium: Use Selenium for JS-heavy sites
        
    Returns:
        Scraped data
    """
    scraper = WebScraper()
    
    try:
        html_content = scraper.fetch_page(url, use_selenium=use_selenium)
        
        if not html_content:
            return {'error': 'Failed to fetch page'}
        
        results = {
            'url': url,
            'timestamp': datetime.now().isoformat(),
            'metadata': scraper.extract_metadata(html_content),
            'text': scraper.extract_text(html_content),
            'links': scraper.extract_links(url, html_content),
            'images': scraper.extract_images(url, html_content),
            'tables': scraper.extract_tables(html_content),
            'structured_data': scraper.extract_structured_data(html_content)
        }
        
        if css_selector:
            results['custom_content'] = scraper.extract_by_css(html_content, css_selector)
        
        # Save results
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"scrape_{timestamp}"
        
        if output_format == 'json':
            scraper.save_to_json(results, f"{filename}.json")
        elif output_format == 'csv':
            if results['tables']:
                scraper.save_to_csv(results['tables'][0], f"{filename}.csv")
        elif output_format == 'excel':
            if results['tables']:
                scraper.save_to_excel(results['tables'][0], f"{filename}.xlsx")
        
        return results
    
    finally:
        scraper.close()


if __name__ == "__main__":
    # Example 1: Simple scraping
    print("Example 1: Basic website scraping")
    result = scrape_website("https://example.com")
    print(f"Scraped {len(result.get('links', []))} links")
    
    # Example 2: Using custom selectors
    print("\nExample 2: Scraping with CSS selector")
    scraper = WebScraper()
    html = scraper.fetch_page("https://example.com")
    if html:
        items = scraper.extract_by_css(html, "p")
        print(f"Found {len(items)} paragraphs")
    
    # Example 3: Pagination
    print("\nExample 3: Scraping with pagination")
    advanced = AdvancedScraper()
    results = advanced.scrape_with_pagination(
        "https://example.com",
        "https://example.com/page/{page}",
        page_start=1,
        page_end=3
    )
    print(f"Scraped {len(results)} pages")
    advanced.save_to_json(results, "paginated_results.json")
