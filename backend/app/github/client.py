"""GitHub API client for fetching PR data and posting reviews."""
import base64
import logging
import re
from typing import Optional, List, Dict, Any, Tuple
from urllib.parse import urlparse

import httpx
from unidiff import PatchSet

from backend.app.core.config import get_settings
from backend.app.schemas import GitHubUserInfo

logger = logging.getLogger(__name__)
settings = get_settings()


class GitHubClient:
    """Async GitHub REST API client."""
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.base_url = settings.GITHUB_API_URL
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self._client: Optional[httpx.AsyncClient] = None
    
    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            headers=self.headers,
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()
    
    @property
    def client(self) -> httpx.AsyncClient:
        if not self._client:
            raise RuntimeError("GitHubClient not initialized. Use async context manager.")
        return self._client
    
    async def get_user(self) -> GitHubUserInfo:
        """Get authenticated user info."""
        response = await self.client.get(f"{self.base_url}/user")
        response.raise_for_status()
        return GitHubUserInfo(**response.json())
    
    async def get_repository(self, owner: str, repo: str) -> Dict[str, Any]:
        """Get repository information."""
        response = await self.client.get(f"{self.base_url}/repos/{owner}/{repo}")
        response.raise_for_status()
        return response.json()
    
    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> Dict[str, Any]:
        """Get pull request details."""
        response = await self.client.get(f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}")
        response.raise_for_status()
        return response.json()
    
    async def get_pull_request_files(
        self, owner: str, repo: str, pr_number: int, per_page: int = 100
    ) -> List[Dict[str, Any]]:
        """Get all files changed in a PR."""
        all_files = []
        page = 1
        
        while True:
            response = await self.client.get(
                f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/files",
                params={"per_page": per_page, "page": page}
            )
            response.raise_for_status()
            files = response.json()
            
            if not files:
                break
                
            all_files.extend(files)
            
            if len(files) < per_page:
                break
            page += 1
        
        return all_files
    
    async def get_file_content(
        self, owner: str, repo: str, path: str, ref: str
    ) -> Optional[str]:
        """Get file content at a specific commit/ref."""
        try:
            response = await self.client.get(
                f"{self.base_url}/repos/{owner}/{repo}/contents/{path}",
                params={"ref": ref}
            )
            
            if response.status_code == 404:
                return None
            
            response.raise_for_status()
            data = response.json()
            
            if data.get("encoding") == "base64":
                content = base64.b64decode(data["content"]).decode("utf-8")
                return content
            
            return data.get("content", "")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    async def get_commit_files(self, owner: str, repo: str, sha: str) -> List[Dict[str, Any]]:
        """Get files changed in a commit."""
        response = await self.client.get(f"{self.base_url}/repos/{owner}/{repo}/commits/{sha}")
        response.raise_for_status()
        return response.json().get("files", [])
    
    async def search_code(
        self, owner: str, repo: str, query: str, per_page: int = 30
    ) -> List[Dict[str, Any]]:
        """Search code in repository."""
        response = await self.client.get(
            f"{self.base_url}/search/code",
            params={"q": f"repo:{owner}/{repo} {query}", "per_page": per_page}
        )
        response.raise_for_status()
        return response.json().get("items", [])
    
    async def create_review(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        commit_sha: str,
        event: str,
        body: str,
        comments: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Create a review on a pull request."""
        response = await self.client.post(
            f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
            json={
                "commit_id": commit_sha,
                "event": event,
                "body": body,
                "comments": comments,
            }
        )
        response.raise_for_status()
        return response.json()
    
    async def create_review_comment(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        commit_sha: str,
        path: str,
        line: int,
        body: str,
        side: str = "RIGHT"
    ) -> Dict[str, Any]:
        """Create a single review comment."""
        response = await self.client.post(
            f"{self.base_url}/repos/{owner}/{repo}/pulls/{pr_number}/comments",
            json={
                "commit_id": commit_sha,
                "path": path,
                "line": line,
                "body": body,
                "side": side,
            }
        )
        response.raise_for_status()
        return response.json()


def parse_pr_url(pr_url: str) -> Tuple[str, str, int]:
    """Parse GitHub PR URL to extract owner, repo, and PR number.
    
    Supports formats:
    - https://github.com/owner/repo/pull/123
    - https://github.com/owner/repo/pull/123/
    - github.com/owner/repo/pull/123
    """
    # Remove protocol and trailing slash
    url = pr_url.rstrip("/")
    if url.startswith("http"):
        parsed = urlparse(url)
        path = parsed.path.lstrip("/")
    else:
        path = url.lstrip("/")
    
    # Match pattern: owner/repo/pull/number
    match = re.match(r"^([^/]+)/([^/]+)/pull/(\d+)$", path)
    if not match:
        raise ValueError(f"Invalid GitHub PR URL format: {pr_url}")
    
    owner, repo, pr_number = match.groups()
    return owner, repo, int(pr_number)


async def fetch_pr_context(
    access_token: str,
    pr_url: str
) -> Dict[str, Any]:
    """Fetch complete PR context for analysis."""
    owner, repo, pr_number = parse_pr_url(pr_url)
    
    async with GitHubClient(access_token) as client:
        # Fetch PR details
        pr_data = await client.get_pull_request(owner, repo, pr_number)
        
        # Fetch changed files
        files = await client.get_pull_request_files(owner, repo, pr_number)
        
        # Get head commit SHA
        head_sha = pr_data["head"]["sha"]
        base_sha = pr_data["base"]["sha"]
        
        # Fetch complete source files at head commit
        source_files = {}
        test_files = {}
        
        for file_data in files:
            filename = file_data["filename"]
            status = file_data["status"]
            
            # Skip binary files and deleted files
            if status == "removed":
                continue
            
            # Try to get file content
            content = await client.get_file_content(owner, repo, filename, head_sha)
            if content is not None:
                # Check if it's a test file
                if _is_test_file(filename):
                    test_files[filename] = content
                else:
                    source_files[filename] = content
        
        # Also search for related test files not in the diff
        test_patterns = _extract_test_patterns(source_files)
        for pattern in test_patterns:
            try:
                results = await client.search_code(owner, repo, pattern)
                for item in results[:5]:  # Limit to 5 per pattern
                    test_content = await client.get_file_content(
                        owner, repo, item["path"], head_sha
                    )
                    if test_content:
                        test_files[item["path"]] = test_content
            except Exception as e:
                logger.warning(f"Failed to search for test pattern {pattern}: {e}")
        
        # Parse patches for detailed changes
        patches = _parse_patches(files)
        
        return {
            "owner": owner,
            "repo": repo,
            "pr_number": pr_number,
            "pr_title": pr_data["title"],
            "pr_description": pr_data["body"] or "",
            "source_branch": pr_data["head"]["ref"],
            "target_branch": pr_data["base"]["ref"],
            "head_sha": head_sha,
            "base_sha": base_sha,
            "files": files,
            "patches": patches,
            "source_files": source_files,
            "test_files": test_files,
            "pr_url": pr_url,
            "repository": {
                "id": pr_data["base"]["repo"]["id"],
                "name": pr_data["base"]["repo"]["name"],
                "full_name": pr_data["base"]["repo"]["full_name"],
                "private": pr_data["base"]["repo"]["private"],
                "default_branch": pr_data["base"]["repo"]["default_branch"],
            }
        }


def _is_test_file(filename: str) -> bool:
    """Check if a file is a test file."""
    test_patterns = [
        "test_", "_test.py", "tests/", "/test/", 
        "spec_", "_spec.py", "specs/", "/spec/",
        "__tests__", "__spec__",
        ".test.", ".spec.",
        "Test.java", "Test.kt", "Test.ts", "Test.tsx",
        "test.go", "_test.go",
        "test.rs", "test_",
    ]
    filename_lower = filename.lower()
    return any(pattern in filename_lower for pattern in test_patterns)


def _extract_test_patterns(source_files: Dict[str, str]) -> List[str]:
    """Extract patterns to search for related test files."""
    patterns = set()
    
    for filename, content in source_files.items():
        # Extract class/function names
        import re
        
        # Python classes and functions
        patterns.update(re.findall(r"^class\s+(\w+)", content, re.MULTILINE))
        patterns.update(re.findall(r"^def\s+(\w+)", content, re.MULTILINE))
        patterns.update(re.findall(r"^async\s+def\s+(\w+)", content, re.MULTILINE))
        
        # JavaScript/TypeScript
        patterns.update(re.findall(r"(?:class|function|const|export)\s+(\w+)", content))
        patterns.update(re.findall(r"export\s+(?:default\s+)?(?:class|function|const)\s+(\w+)", content))
    
    # Filter and format patterns
    test_patterns = []
    for pattern in patterns:
        if len(pattern) > 2 and not pattern.startswith("_"):
            test_patterns.append(f"test {pattern}")
            test_patterns.append(f"{pattern} test")
    
    return test_patterns[:20]  # Limit search patterns


def _normalize_patch_text(patch_text: str, filename: str) -> str:
    """Make a GitHub ``patch`` field parseable by unidiff.

    GitHub returns only the hunk body (starting with ``@@``) for each file
    rather than a complete unified diff. unidiff requires the ``---``/``+++``
    file headers, so add them when they are missing.
    """
    text = (patch_text or "").lstrip("\n")
    if not text:
        return text
    if text.startswith("diff --git ") or text.startswith("--- "):
        return text
    if text.startswith("@@"):
        return f"--- a/{filename}\n+++ b/{filename}\n{text}"
    return text


def _parse_patches(files: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Parse unidiff patches from GitHub file data."""
    patches = {}
    
    for file_data in files:
        filename = file_data["filename"]
        patch_text = _normalize_patch_text(file_data.get("patch", ""), filename)
        
        if not patch_text:
            patches[filename] = {
                "status": file_data["status"],
                "additions": file_data["additions"],
                "deletions": file_data["deletions"],
                "changes": file_data["changes"],
                "hunks": [],
            }
            continue
        
        try:
            patch_set = PatchSet(patch_text)
            hunks = []
            
            for patched_file in patch_set:
                for hunk in patched_file:
                    hunk_data = {
                        "source_start": hunk.source_start,
                        "source_length": hunk.source_length,
                        "target_start": hunk.target_start,
                        "target_length": hunk.target_length,
                        "lines": [],
                    }
                    
                    for line in hunk:
                        hunk_data["lines"].append({
                            "line_type": line.line_type,  # "+", "-", " "
                            "source_line_no": line.source_line_no,
                            "target_line_no": line.target_line_no,
                            "value": line.value.rstrip("\n"),
                        })
                    
                    hunks.append(hunk_data)
            
            patches[filename] = {
                "status": file_data["status"],
                "additions": file_data["additions"],
                "deletions": file_data["deletions"],
                "changes": file_data["changes"],
                "hunks": hunks,
            }
        except Exception as e:
            logger.warning(f"Failed to parse patch for {filename}: {e}")
            patches[filename] = {
                "status": file_data["status"],
                "additions": file_data["additions"],
                "deletions": file_data["deletions"],
                "changes": file_data["changes"],
                "hunks": [],
                "parse_error": str(e),
            }
    
    return patches


async def verify_commit_unchanged(
    access_token: str,
    owner: str,
    repo: str,
    pr_number: int,
    expected_sha: str
) -> bool:
    """Verify PR head commit hasn't changed."""
    async with GitHubClient(access_token) as client:
        pr_data = await client.get_pull_request(owner, repo, pr_number)
        return pr_data["head"]["sha"] == expected_sha