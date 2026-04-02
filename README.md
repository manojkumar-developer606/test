# Git Service Tester

A standalone FastAPI application to test all Git service methods (GitHub, GitLab, Bitbucket).

## Quick Start

```bash
# Navigate to the folder
cd git_service_tester

# Install dependencies
pip install -r requirements.txt

# Run the app
python main.py
```

Then open **http://localhost:8888** in your browser.

## Features

- **Add Credentials**: Store GitHub/GitLab/Bitbucket tokens
- **Test Methods**: Test all Git service operations
- **View Results**: See JSON responses and errors
- **Test History**: Track all test executions

## Supported Methods

| Method | Description | Parameters |
|--------|-------------|------------|
| `authenticate` | Verify token is valid | None |
| `get_authenticated_user` | Get current user info | None |
| `list_repositories` | List all accessible repos | None |
| `list_branches` | List branches in a repo | `repo` |
| `fetch_files` | List files in a path | `repo`, `branch`, `path` |
| `get_file_content` | Get file content | `repo`, `branch`, `path` |
| `create_branch` | Create a new branch | `repo`, `branch_name`, `from_branch` |
| `commit_files` | Commit file changes | `repo`, `branch`, `file_path`, `file_content`, `commit_message` |
| `list_pull_requests` | List PRs/MRs | `repo`, `state` |
| `create_pull_request` | Create a PR/MR | `repo`, `title`, `body`, `source_branch`, `target_branch` |

## Getting Tokens

### GitHub
1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. Select scopes: `repo`, `user`

### GitLab
1. Go to https://gitlab.com/-/profile/personal_access_tokens
2. Create token with scopes: `api`, `read_user`, `write_repository`

### Bitbucket
1. Go to https://bitbucket.org/account/settings/app-passwords/
2. Create app password with repository permissions

## Database

Uses SQLite (`git_tester.db`) to store:
- Credentials (tokens stored as plain text for testing only)
- Test results history

## Files

```
git_service_tester/
├── main.py          # FastAPI app with HTML UI
├── models.py        # Pydantic & SQLAlchemy models
├── adapters.py      # GitHub, GitLab, Bitbucket adapters
├── database.py      # SQLite setup
├── requirements.txt # Dependencies
└── README.md        # This file
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | HTML UI |
| `/api/credentials` | GET | List credentials |
| `/api/credentials` | POST | Add credential |
| `/api/credentials/{id}` | DELETE | Delete credential |
| `/api/test` | POST | Run a test |
| `/api/history` | GET | Get test history |
| `/api/history/{id}` | GET | Get test detail |

## Screenshots

The UI provides:
1. **Left Panel**: Credential management + test history
2. **Right Panel**: Method selection + parameters + results

## Notes

- This is a **testing tool only** - tokens are stored in plain text
- For production, use encrypted storage
- SQLite database is created automatically on first run
