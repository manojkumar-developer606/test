"""
Git Provider Adapters - Standalone version for testing
"""

import base64
import httpx
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from datetime import datetime

from models import (
    GitProvider, GitCredentials, GitFile, GitBranch, GitCommit,
    GitPullRequest, GitPipeline, GitPipelineConfig, GitRepository,
    FileCommitRequest, PRState, PipelineStatus
)


class GitProviderError(Exception):
    """Base exception for Git provider errors."""
    def __init__(self, message: str, status_code: int = None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class GitProviderAdapter(ABC):
    """Abstract base class for Git provider adapters."""
    
    def __init__(self, credentials: GitCredentials):
        self.credentials = credentials
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    @abstractmethod
    def provider(self) -> GitProvider:
        pass
    
    @property
    @abstractmethod
    def base_url(self) -> str:
        pass
    
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=self._get_headers(),
                timeout=30.0
            )
        return self._client
    
    @abstractmethod
    def _get_headers(self) -> Dict[str, str]:
        pass
    
    @abstractmethod
    async def authenticate(self) -> bool:
        pass
    
    @abstractmethod
    async def get_authenticated_user(self) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    async def list_repositories(self) -> List[GitRepository]:
        pass
    
    @abstractmethod
    async def fetch_files(self, repo: str, branch: str, path: str = "") -> List[GitFile]:
        pass
    
    @abstractmethod
    async def get_file_content(self, repo: str, branch: str, path: str) -> GitFile:
        pass
    
    @abstractmethod
    async def list_branches(self, repo: str) -> List[GitBranch]:
        pass
    
    @abstractmethod
    async def create_branch(self, repo: str, branch_name: str, from_branch: str) -> GitBranch:
        pass
    
    @abstractmethod
    async def commit_files(
        self, repo: str, branch: str, files: List[FileCommitRequest],
        commit_message: str
    ) -> GitCommit:
        pass
    
    @abstractmethod
    async def list_pull_requests(self, repo: str, state: str = "open") -> List[GitPullRequest]:
        pass
    
    @abstractmethod
    async def create_pull_request(
        self, repo: str, title: str, body: str,
        source_branch: str, target_branch: str
    ) -> GitPullRequest:
        pass
    
    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None


class GitHubAdapter(GitProviderAdapter):
    """GitHub API adapter."""
    
    @property
    def provider(self) -> GitProvider:
        return GitProvider.GITHUB
    
    @property
    def base_url(self) -> str:
        return self.credentials.base_url or "https://api.github.com"
    
    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.credentials.token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }
    
    async def authenticate(self) -> bool:
        client = await self._get_client()
        response = await client.get("/user")
        return response.status_code == 200
    
    async def get_authenticated_user(self) -> Dict[str, Any]:
        client = await self._get_client()
        response = await client.get("/user")
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get user: {response.text}", response.status_code)
        return response.json()
    
    async def list_repositories(self) -> List[GitRepository]:
        client = await self._get_client()
        response = await client.get("/user/repos", params={"per_page": 100, "sort": "updated"})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list repos: {response.text}", response.status_code)
        
        repos = []
        for r in response.json():
            repos.append(GitRepository(
                id=str(r["id"]),
                name=r["name"],
                full_name=r["full_name"],
                description=r.get("description"),
                default_branch=r.get("default_branch", "main"),
                private=r.get("private", False),
                url=r.get("html_url"),
                clone_url=r.get("clone_url"),
                ssh_url=r.get("ssh_url")
            ))
        return repos
    
    async def fetch_files(self, repo: str, branch: str, path: str = "") -> List[GitFile]:
        client = await self._get_client()
        url = f"/repos/{repo}/contents/{path}"
        response = await client.get(url, params={"ref": branch})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to fetch files: {response.text}", response.status_code)
        
        data = response.json()
        if isinstance(data, dict):
            data = [data]
        
        files = []
        for item in data:
            files.append(GitFile(
                path=item["path"],
                name=item["name"],
                type="dir" if item["type"] == "dir" else "file",
                size=item.get("size"),
                sha=item.get("sha"),
                url=item.get("html_url")
            ))
        return files
    
    async def get_file_content(self, repo: str, branch: str, path: str) -> GitFile:
        client = await self._get_client()
        url = f"/repos/{repo}/contents/{path}"
        response = await client.get(url, params={"ref": branch})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get file: {response.text}", response.status_code)
        
        data = response.json()
        content = None
        if data.get("content"):
            content = base64.b64decode(data["content"]).decode("utf-8")
        
        return GitFile(
            path=data["path"],
            name=data["name"],
            type="file",
            size=data.get("size"),
            sha=data.get("sha"),
            content=content,
            encoding=data.get("encoding"),
            url=data.get("html_url")
        )
    
    async def list_branches(self, repo: str) -> List[GitBranch]:
        client = await self._get_client()
        response = await client.get(f"/repos/{repo}/branches", params={"per_page": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list branches: {response.text}", response.status_code)
        
        # Get default branch
        repo_response = await client.get(f"/repos/{repo}")
        default_branch = repo_response.json().get("default_branch", "main") if repo_response.status_code == 200 else "main"
        
        branches = []
        for b in response.json():
            branches.append(GitBranch(
                name=b["name"],
                sha=b["commit"]["sha"],
                protected=b.get("protected", False),
                default=b["name"] == default_branch
            ))
        return branches
    
    async def create_branch(self, repo: str, branch_name: str, from_branch: str) -> GitBranch:
        client = await self._get_client()
        
        # Get SHA of source branch
        ref_response = await client.get(f"/repos/{repo}/git/ref/heads/{from_branch}")
        if ref_response.status_code != 200:
            raise GitProviderError(f"Source branch not found: {from_branch}", ref_response.status_code)
        
        sha = ref_response.json()["object"]["sha"]
        
        # Create new branch
        response = await client.post(
            f"/repos/{repo}/git/refs",
            json={"ref": f"refs/heads/{branch_name}", "sha": sha}
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create branch: {response.text}", response.status_code)
        
        return GitBranch(name=branch_name, sha=sha, protected=False, default=False)
    
    async def commit_files(
        self, repo: str, branch: str, files: List[FileCommitRequest],
        commit_message: str
    ) -> GitCommit:
        client = await self._get_client()
        
        # For single file, use simpler API
        if len(files) == 1:
            file = files[0]
            
            # Check if file exists to get SHA
            existing_response = await client.get(f"/repos/{repo}/contents/{file.path}", params={"ref": branch})
            sha = existing_response.json().get("sha") if existing_response.status_code == 200 else None
            
            payload = {
                "message": commit_message,
                "content": base64.b64encode(file.content.encode()).decode(),
                "branch": branch
            }
            if sha:
                payload["sha"] = sha
            
            response = await client.put(f"/repos/{repo}/contents/{file.path}", json=payload)
            if response.status_code not in [200, 201]:
                raise GitProviderError(f"Failed to commit: {response.text}", response.status_code)
            
            commit_data = response.json()["commit"]
            return GitCommit(
                sha=commit_data["sha"],
                message=commit_data["message"],
                author_name=commit_data["author"]["name"],
                author_email=commit_data["author"]["email"],
                authored_date=datetime.fromisoformat(commit_data["author"]["date"].replace("Z", "+00:00")),
                url=commit_data.get("html_url")
            )
        
        # For multiple files, use tree API
        # Get current commit SHA
        ref_response = await client.get(f"/repos/{repo}/git/ref/heads/{branch}")
        if ref_response.status_code != 200:
            raise GitProviderError(f"Branch not found: {branch}", ref_response.status_code)
        
        base_sha = ref_response.json()["object"]["sha"]
        
        # Get base tree
        commit_response = await client.get(f"/repos/{repo}/git/commits/{base_sha}")
        base_tree_sha = commit_response.json()["tree"]["sha"]
        
        # Create blobs and tree entries
        tree_entries = []
        for file in files:
            blob_response = await client.post(
                f"/repos/{repo}/git/blobs",
                json={"content": file.content, "encoding": "utf-8"}
            )
            if blob_response.status_code != 201:
                raise GitProviderError(f"Failed to create blob: {blob_response.text}")
            
            tree_entries.append({
                "path": file.path,
                "mode": file.mode,
                "type": "blob",
                "sha": blob_response.json()["sha"]
            })
        
        # Create tree
        tree_response = await client.post(
            f"/repos/{repo}/git/trees",
            json={"base_tree": base_tree_sha, "tree": tree_entries}
        )
        if tree_response.status_code != 201:
            raise GitProviderError(f"Failed to create tree: {tree_response.text}")
        
        new_tree_sha = tree_response.json()["sha"]
        
        # Create commit
        commit_response = await client.post(
            f"/repos/{repo}/git/commits",
            json={
                "message": commit_message,
                "tree": new_tree_sha,
                "parents": [base_sha]
            }
        )
        if commit_response.status_code != 201:
            raise GitProviderError(f"Failed to create commit: {commit_response.text}")
        
        new_commit = commit_response.json()
        
        # Update branch ref
        await client.patch(
            f"/repos/{repo}/git/refs/heads/{branch}",
            json={"sha": new_commit["sha"]}
        )
        
        return GitCommit(
            sha=new_commit["sha"],
            message=new_commit["message"],
            author_name=new_commit["author"]["name"],
            author_email=new_commit["author"]["email"],
            authored_date=datetime.fromisoformat(new_commit["author"]["date"].replace("Z", "+00:00")),
            url=new_commit.get("html_url")
        )
    
    async def list_pull_requests(self, repo: str, state: str = "open") -> List[GitPullRequest]:
        client = await self._get_client()
        response = await client.get(f"/repos/{repo}/pulls", params={"state": state, "per_page": 50})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list PRs: {response.text}", response.status_code)
        
        prs = []
        for pr in response.json():
            pr_state = PRState.MERGED if pr.get("merged_at") else PRState(pr["state"])
            prs.append(GitPullRequest(
                id=pr["id"],
                number=pr["number"],
                title=pr["title"],
                body=pr.get("body"),
                state=pr_state,
                source_branch=pr["head"]["ref"],
                target_branch=pr["base"]["ref"],
                author=pr["user"]["login"],
                created_at=datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00")),
                updated_at=datetime.fromisoformat(pr["updated_at"].replace("Z", "+00:00")) if pr.get("updated_at") else None,
                merged_at=datetime.fromisoformat(pr["merged_at"].replace("Z", "+00:00")) if pr.get("merged_at") else None,
                url=pr.get("html_url"),
                mergeable=pr.get("mergeable"),
                draft=pr.get("draft", False),
                labels=[l["name"] for l in pr.get("labels", [])],
                reviewers=[r["login"] for r in pr.get("requested_reviewers", [])]
            ))
        return prs
    
    async def create_pull_request(
        self, repo: str, title: str, body: str,
        source_branch: str, target_branch: str
    ) -> GitPullRequest:
        client = await self._get_client()
        response = await client.post(
            f"/repos/{repo}/pulls",
            json={
                "title": title,
                "body": body,
                "head": source_branch,
                "base": target_branch
            }
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create PR: {response.text}", response.status_code)
        
        pr = response.json()
        return GitPullRequest(
            id=pr["id"],
            number=pr["number"],
            title=pr["title"],
            body=pr.get("body"),
            state=PRState(pr["state"]),
            source_branch=pr["head"]["ref"],
            target_branch=pr["base"]["ref"],
            author=pr["user"]["login"],
            created_at=datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00")),
            url=pr.get("html_url"),
            draft=pr.get("draft", False)
        )


class GitLabAdapter(GitProviderAdapter):
    """GitLab API adapter."""
    
    @property
    def provider(self) -> GitProvider:
        return GitProvider.GITLAB
    
    @property
    def base_url(self) -> str:
        return self.credentials.base_url or "https://gitlab.com/api/v4"
    
    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.credentials.token}",
            "Content-Type": "application/json"
        }
    
    def _encode_path(self, path: str) -> str:
        """URL encode project path for GitLab API."""
        return path.replace("/", "%2F")
    
    async def authenticate(self) -> bool:
        client = await self._get_client()
        response = await client.get("/user")
        return response.status_code == 200
    
    async def get_authenticated_user(self) -> Dict[str, Any]:
        client = await self._get_client()
        response = await client.get("/user")
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get user: {response.text}", response.status_code)
        return response.json()
    
    async def list_repositories(self) -> List[GitRepository]:
        client = await self._get_client()
        response = await client.get("/projects", params={"membership": True, "per_page": 100, "order_by": "updated_at"})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list repos: {response.text}", response.status_code)
        
        repos = []
        for r in response.json():
            repos.append(GitRepository(
                id=str(r["id"]),
                name=r["name"],
                full_name=r["path_with_namespace"],
                description=r.get("description"),
                default_branch=r.get("default_branch", "main"),
                private=r.get("visibility") == "private",
                url=r.get("web_url"),
                clone_url=r.get("http_url_to_repo"),
                ssh_url=r.get("ssh_url_to_repo")
            ))
        return repos
    
    async def fetch_files(self, repo: str, branch: str, path: str = "") -> List[GitFile]:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        url = f"/projects/{encoded_repo}/repository/tree"
        response = await client.get(url, params={"ref": branch, "path": path, "per_page": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to fetch files: {response.text}", response.status_code)
        
        files = []
        for item in response.json():
            files.append(GitFile(
                path=item["path"],
                name=item["name"],
                type="dir" if item["type"] == "tree" else "file",
                sha=item.get("id")
            ))
        return files
    
    async def get_file_content(self, repo: str, branch: str, path: str) -> GitFile:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        encoded_path = self._encode_path(path)
        url = f"/projects/{encoded_repo}/repository/files/{encoded_path}"
        response = await client.get(url, params={"ref": branch})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get file: {response.text}", response.status_code)
        
        data = response.json()
        content = base64.b64decode(data["content"]).decode("utf-8") if data.get("content") else None
        
        return GitFile(
            path=data["file_path"],
            name=data["file_name"],
            type="file",
            size=data.get("size"),
            sha=data.get("blob_id"),
            content=content,
            encoding=data.get("encoding")
        )
    
    async def list_branches(self, repo: str) -> List[GitBranch]:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        response = await client.get(f"/projects/{encoded_repo}/repository/branches", params={"per_page": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list branches: {response.text}", response.status_code)
        
        branches = []
        for b in response.json():
            branches.append(GitBranch(
                name=b["name"],
                sha=b["commit"]["id"],
                protected=b.get("protected", False),
                default=b.get("default", False)
            ))
        return branches
    
    async def create_branch(self, repo: str, branch_name: str, from_branch: str) -> GitBranch:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        
        response = await client.post(
            f"/projects/{encoded_repo}/repository/branches",
            json={"branch": branch_name, "ref": from_branch}
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create branch: {response.text}", response.status_code)
        
        data = response.json()
        return GitBranch(
            name=data["name"],
            sha=data["commit"]["id"],
            protected=data.get("protected", False),
            default=False
        )
    
    async def commit_files(
        self, repo: str, branch: str, files: List[FileCommitRequest],
        commit_message: str
    ) -> GitCommit:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        
        actions = []
        for file in files:
            # Check if file exists
            encoded_path = self._encode_path(file.path)
            check_response = await client.get(
                f"/projects/{encoded_repo}/repository/files/{encoded_path}",
                params={"ref": branch}
            )
            action = "update" if check_response.status_code == 200 else "create"
            
            actions.append({
                "action": action,
                "file_path": file.path,
                "content": file.content
            })
        
        response = await client.post(
            f"/projects/{encoded_repo}/repository/commits",
            json={
                "branch": branch,
                "commit_message": commit_message,
                "actions": actions
            }
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to commit: {response.text}", response.status_code)
        
        data = response.json()
        return GitCommit(
            sha=data["id"],
            message=data["message"],
            author_name=data["author_name"],
            author_email=data["author_email"],
            authored_date=datetime.fromisoformat(data["authored_date"].replace("Z", "+00:00")),
            url=data.get("web_url")
        )
    
    async def list_pull_requests(self, repo: str, state: str = "open") -> List[GitPullRequest]:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        
        gl_state = "opened" if state == "open" else state
        response = await client.get(
            f"/projects/{encoded_repo}/merge_requests",
            params={"state": gl_state, "per_page": 50}
        )
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list MRs: {response.text}", response.status_code)
        
        prs = []
        for mr in response.json():
            if mr["state"] == "merged":
                pr_state = PRState.MERGED
            elif mr["state"] == "closed":
                pr_state = PRState.CLOSED
            else:
                pr_state = PRState.OPEN
            
            prs.append(GitPullRequest(
                id=mr["id"],
                number=mr["iid"],
                title=mr["title"],
                body=mr.get("description"),
                state=pr_state,
                source_branch=mr["source_branch"],
                target_branch=mr["target_branch"],
                author=mr["author"]["username"],
                created_at=datetime.fromisoformat(mr["created_at"].replace("Z", "+00:00")),
                updated_at=datetime.fromisoformat(mr["updated_at"].replace("Z", "+00:00")) if mr.get("updated_at") else None,
                merged_at=datetime.fromisoformat(mr["merged_at"].replace("Z", "+00:00")) if mr.get("merged_at") else None,
                url=mr.get("web_url"),
                draft=mr.get("draft", False),
                labels=mr.get("labels", [])
            ))
        return prs
    
    async def create_pull_request(
        self, repo: str, title: str, body: str,
        source_branch: str, target_branch: str
    ) -> GitPullRequest:
        client = await self._get_client()
        encoded_repo = self._encode_path(repo)
        
        response = await client.post(
            f"/projects/{encoded_repo}/merge_requests",
            json={
                "title": title,
                "description": body,
                "source_branch": source_branch,
                "target_branch": target_branch
            }
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create MR: {response.text}", response.status_code)
        
        mr = response.json()
        return GitPullRequest(
            id=mr["id"],
            number=mr["iid"],
            title=mr["title"],
            body=mr.get("description"),
            state=PRState.OPEN,
            source_branch=mr["source_branch"],
            target_branch=mr["target_branch"],
            author=mr["author"]["username"],
            created_at=datetime.fromisoformat(mr["created_at"].replace("Z", "+00:00")),
            url=mr.get("web_url"),
            draft=mr.get("draft", False)
        )


class BitbucketAdapter(GitProviderAdapter):
    """Bitbucket API adapter."""
    
    @property
    def provider(self) -> GitProvider:
        return GitProvider.BITBUCKET
    
    @property
    def base_url(self) -> str:
        return self.credentials.base_url or "https://api.bitbucket.org/2.0"
    
    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.credentials.token}",
            "Content-Type": "application/json"
        }
    
    async def authenticate(self) -> bool:
        client = await self._get_client()
        response = await client.get("/user")
        return response.status_code == 200
    
    async def get_authenticated_user(self) -> Dict[str, Any]:
        client = await self._get_client()
        response = await client.get("/user")
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get user: {response.text}", response.status_code)
        return response.json()
    
    async def list_repositories(self) -> List[GitRepository]:
        client = await self._get_client()
        
        # Get current user first
        user_response = await client.get("/user")
        if user_response.status_code != 200:
            raise GitProviderError(f"Failed to get user: {user_response.text}")
        
        username = user_response.json().get("username")
        
        response = await client.get(f"/repositories/{username}", params={"pagelen": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list repos: {response.text}", response.status_code)
        
        repos = []
        for r in response.json().get("values", []):
            repos.append(GitRepository(
                id=r["uuid"],
                name=r["name"],
                full_name=r["full_name"],
                description=r.get("description"),
                default_branch=r.get("mainbranch", {}).get("name", "main"),
                private=r.get("is_private", False),
                url=r.get("links", {}).get("html", {}).get("href"),
                clone_url=next((l["href"] for l in r.get("links", {}).get("clone", []) if l["name"] == "https"), None),
                ssh_url=next((l["href"] for l in r.get("links", {}).get("clone", []) if l["name"] == "ssh"), None)
            ))
        return repos
    
    async def fetch_files(self, repo: str, branch: str, path: str = "") -> List[GitFile]:
        client = await self._get_client()
        url = f"/repositories/{repo}/src/{branch}/{path}"
        response = await client.get(url, params={"pagelen": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to fetch files: {response.text}", response.status_code)
        
        files = []
        for item in response.json().get("values", []):
            files.append(GitFile(
                path=item["path"],
                name=item["path"].split("/")[-1],
                type="dir" if item["type"] == "commit_directory" else "file",
                size=item.get("size"),
                sha=item.get("commit", {}).get("hash")
            ))
        return files
    
    async def get_file_content(self, repo: str, branch: str, path: str) -> GitFile:
        client = await self._get_client()
        url = f"/repositories/{repo}/src/{branch}/{path}"
        response = await client.get(url)
        if response.status_code != 200:
            raise GitProviderError(f"Failed to get file: {response.text}", response.status_code)
        
        content = response.text
        
        return GitFile(
            path=path,
            name=path.split("/")[-1],
            type="file",
            content=content
        )
    
    async def list_branches(self, repo: str) -> List[GitBranch]:
        client = await self._get_client()
        response = await client.get(f"/repositories/{repo}/refs/branches", params={"pagelen": 100})
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list branches: {response.text}", response.status_code)
        
        # Get default branch
        repo_response = await client.get(f"/repositories/{repo}")
        default_branch = repo_response.json().get("mainbranch", {}).get("name", "main") if repo_response.status_code == 200 else "main"
        
        branches = []
        for b in response.json().get("values", []):
            branches.append(GitBranch(
                name=b["name"],
                sha=b["target"]["hash"],
                default=b["name"] == default_branch
            ))
        return branches
    
    async def create_branch(self, repo: str, branch_name: str, from_branch: str) -> GitBranch:
        client = await self._get_client()
        
        # Get SHA of source branch
        ref_response = await client.get(f"/repositories/{repo}/refs/branches/{from_branch}")
        if ref_response.status_code != 200:
            raise GitProviderError(f"Source branch not found: {from_branch}", ref_response.status_code)
        
        sha = ref_response.json()["target"]["hash"]
        
        # Create branch
        response = await client.post(
            f"/repositories/{repo}/refs/branches",
            json={"name": branch_name, "target": {"hash": sha}}
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create branch: {response.text}", response.status_code)
        
        return GitBranch(name=branch_name, sha=sha, protected=False, default=False)
    
    async def commit_files(
        self, repo: str, branch: str, files: List[FileCommitRequest],
        commit_message: str
    ) -> GitCommit:
        client = await self._get_client()
        
        # Bitbucket uses multipart form for commits
        form_data = {"message": commit_message, "branch": branch}
        
        for file in files:
            form_data[file.path] = file.content
        
        response = await client.post(
            f"/repositories/{repo}/src",
            data=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to commit: {response.text}", response.status_code)
        
        # Get latest commit
        commits_response = await client.get(
            f"/repositories/{repo}/commits/{branch}",
            params={"pagelen": 1}
        )
        if commits_response.status_code == 200:
            commit = commits_response.json().get("values", [{}])[0]
            return GitCommit(
                sha=commit.get("hash", ""),
                message=commit.get("message", commit_message),
                author_name=commit.get("author", {}).get("user", {}).get("display_name", ""),
                author_email=commit.get("author", {}).get("raw", "").split("<")[-1].rstrip(">") if commit.get("author") else "",
                authored_date=datetime.fromisoformat(commit["date"].replace("Z", "+00:00")) if commit.get("date") else datetime.now(),
                url=commit.get("links", {}).get("html", {}).get("href")
            )
        
        return GitCommit(
            sha="",
            message=commit_message,
            author_name="",
            author_email="",
            authored_date=datetime.now()
        )
    
    async def list_pull_requests(self, repo: str, state: str = "open") -> List[GitPullRequest]:
        client = await self._get_client()
        bb_state = "OPEN" if state == "open" else state.upper()
        response = await client.get(
            f"/repositories/{repo}/pullrequests",
            params={"state": bb_state, "pagelen": 50}
        )
        if response.status_code != 200:
            raise GitProviderError(f"Failed to list PRs: {response.text}", response.status_code)
        
        prs = []
        for pr in response.json().get("values", []):
            if pr["state"] == "MERGED":
                pr_state = PRState.MERGED
            elif pr["state"] == "DECLINED":
                pr_state = PRState.CLOSED
            else:
                pr_state = PRState.OPEN
            
            prs.append(GitPullRequest(
                id=pr["id"],
                number=pr["id"],
                title=pr["title"],
                body=pr.get("description"),
                state=pr_state,
                source_branch=pr["source"]["branch"]["name"],
                target_branch=pr["destination"]["branch"]["name"],
                author=pr["author"]["display_name"],
                created_at=datetime.fromisoformat(pr["created_on"].replace("Z", "+00:00")),
                updated_at=datetime.fromisoformat(pr["updated_on"].replace("Z", "+00:00")) if pr.get("updated_on") else None,
                url=pr.get("links", {}).get("html", {}).get("href")
            ))
        return prs
    
    async def create_pull_request(
        self, repo: str, title: str, body: str,
        source_branch: str, target_branch: str
    ) -> GitPullRequest:
        client = await self._get_client()
        
        response = await client.post(
            f"/repositories/{repo}/pullrequests",
            json={
                "title": title,
                "description": body,
                "source": {"branch": {"name": source_branch}},
                "destination": {"branch": {"name": target_branch}}
            }
        )
        if response.status_code not in [200, 201]:
            raise GitProviderError(f"Failed to create PR: {response.text}", response.status_code)
        
        pr = response.json()
        return GitPullRequest(
            id=pr["id"],
            number=pr["id"],
            title=pr["title"],
            body=pr.get("description"),
            state=PRState.OPEN,
            source_branch=pr["source"]["branch"]["name"],
            target_branch=pr["destination"]["branch"]["name"],
            author=pr["author"]["display_name"],
            created_at=datetime.fromisoformat(pr["created_on"].replace("Z", "+00:00")),
            url=pr.get("links", {}).get("html", {}).get("href")
        )


def get_adapter(provider: GitProvider, credentials: GitCredentials) -> GitProviderAdapter:
    """Factory function to get the appropriate adapter."""
    adapters = {
        GitProvider.GITHUB: GitHubAdapter,
        GitProvider.GITLAB: GitLabAdapter,
        GitProvider.BITBUCKET: BitbucketAdapter
    }
    
    adapter_class = adapters.get(provider)
    if not adapter_class:
        raise ValueError(f"Unsupported provider: {provider}")
    
    return adapter_class(credentials)
