from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin, urlparse

app = FastAPI(
    title="Smart Contact & Tech-Stack Extractor API",
    description="Real-time B2B Lead Extractor: Deep-crawl emails, phones, social links, and website tech-stack (Shopify, WordPress, React, Ads Pixels).",
    version="1.0.0"
)

class WebsiteRequest(BaseModel):
    url: str
    deep_scan: bool = True

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

IGNORED_EMAIL_DOMAINS = ["example.com", "domain.com", "sentry.io", "wixpress.com", "w3.org", "schema.org"]
IGNORED_EXTENSIONS = [".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js"]

def extract_details_from_html(html: str):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    # 1. Clean Emails
    raw_emails = set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", html))
    clean_emails = []
    for email in raw_emails:
        email_lower = email.lower()
        if not any(email_lower.endswith(ext) for ext in IGNORED_EXTENSIONS):
            if not any(dom in email_lower for dom in IGNORED_EMAIL_DOMAINS):
                clean_emails.append(email_lower)

    # 2. Phone Numbers
    phones = set(re.findall(r"(\+?\d{1,3}[-.\s]?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,5})", text))
    valid_phones = [p.strip() for p in phones if len(re.sub(r"\D", "", p)) >= 9][:5]

    # 3. Social Media Links
    socials = {"linkedin": [], "facebook": [], "instagram": [], "twitter_x": [], "youtube": []}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "https://linkedin.com" in href and href not in socials["linkedin"]:
            socials["linkedin"].append(href)
        elif "https://facebook.com" in href and href not in socials["facebook"]:
            socials["facebook"].append(href)
        elif "https://instagram.com" in href and href not in socials["instagram"]:
            socials["instagram"].append(href)
        elif ("https://twitter.com" in href or "https://x.com" in href) and href not in socials["twitter_x"]:
            socials["twitter_x"].append(href)
        elif "https://youtube.com" in href and href not in socials["youtube"]:
            socials["youtube"].append(href)

    # 4. Tech-Stack & Marketing Pixel Detection
    html_lower = html.lower()
    tech_stack = []
    if "wp-content" in html_lower or "wordpress" in html_lower:
        tech_stack.append("WordPress")
    if "https://shopify.com" in html_lower or "shopify" in html_lower:
        tech_stack.append("Shopify")
    if "__next" in html_lower or "_next/static" in html_lower:
        tech_stack.append("Next.js / React")
    elif "react" in html_lower:
        tech_stack.append("React")
    if "wix.com" in html_lower:
        tech_stack.append("Wix")
    if "webflow" in html_lower:
        tech_stack.append("Webflow")
    if "fbevents.js" in html_lower or "connect.facebook.net" in html_lower:
        tech_stack.append("Meta / Facebook Pixel (Active Ads)")
    if "googletagmanager.com" in html_lower or "gtag(" in html_lower:
        tech_stack.append("Google Analytics / Tag Manager")
    if "hubspot" in html_lower:
        tech_stack.append("HubSpot CRM")

    title = soup.title.string.strip() if soup.title and soup.title.string else "No Title"
    return clean_emails, valid_phones, socials, tech_stack, title, soup

@app.get("/")
def home():
    return {"status": "Smart Contact & Tech-Stack Extractor API is Live!"}

@app.post("/extract")
def extract_lead_data(req: WebsiteRequest):
    target_url = req.url.strip()
    if not target_url.startswith("http"):
        target_url = "https://" + target_url

    try:
        res = requests.get(target_url, headers=HEADERS, timeout=10)
        emails, phones, socials, tech_stack, title, soup = extract_details_from_html(res.text)

        # Deep-Crawl /contact or /about if no email found on homepage
        crawled_pages = [target_url]
        if req.deep_scan and len(emails) == 0:
            contact_links = []
            for a in soup.find_all("a", href=True):
                href_lower = a["href"].lower()
                if any(word in href_lower for word in ["contact", "about", "team", "support"]):
                    full_link = urljoin(target_url, a["href"])
                    if urlparse(full_link).netloc == urlparse(target_url).netloc and full_link not in contact_links:
                        contact_links.append(full_link)

            for sub_url in contact_links[:2]:
                try:
                    sub_res = requests.get(sub_url, headers=HEADERS, timeout=7)
                    sub_emails, sub_phones, sub_socials, _, _, _ = extract_details_from_html(sub_res.text)
                    emails.extend(sub_emails)
                    phones.extend(sub_phones)
                    crawled_pages.append(sub_url)
                except Exception:
                    continue

        return {
            "status": "success",
            "website": target_url,
            "page_title": title,
            "emails": list(set(emails)),
            "phones": list(set(phones))[:5],
            "tech_stack_and_pixels": list(set(tech_stack)),
            "social_profiles": socials,
            "pages_scanned": crawled_pages
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not scan website: {str(e)}")
