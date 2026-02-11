# Platform scrapers module
from .base import FetchContext, FetchResult, error, skipped, success
from .codeforces import fetch as fetch_codeforces
from .github import fetch as fetch_github
from .leetcode import fetch as fetch_leetcode
from .linkedin import fetch as fetch_linkedin
