"""
Git Service Tester - FastAPI Application
A standalone app to test all Git service methods
"""

import json
import time
from datetime import datetime
from typing import Optional, List
from uuid import uuid4

from fastapi import FastAPI, Depends, HTTPException, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import init_db, get_db, engine
from models import StoredCredential, TestResult, GitProvider, GitCredentials, FileCommitRequest, OAuthConfig, OAuthToken
from adapters import get_adapter, GitProviderError

# Initialize app
app = FastAPI(title="Git Service Tester", version="1.0.0")

# Initialize database on startup
@app.on_event("startup")
async def startup():
    init_db()


# Pydantic models for API
class CredentialCreate(BaseModel):
    name: str
    provider: str
    token: str
    base_url: Optional[str] = None
    username: Optional[str] = None


class TestRequest(BaseModel):
    credential_id: str
    method: str
    params: dict = {}


class OAuthConfigCreate(BaseModel):
    name: str
    provider: str
    client_id: str
    client_secret: str
    redirect_uri: Optional[str] = None
    scopes: Optional[str] = None
    auth_url: Optional[str] = None
    token_url: Optional[str] = None


# OAuth provider configurations
OAUTH_PROVIDERS = {
    "github": {
        "auth_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "default_scopes": "repo,user,read:org"
    },
    "gitlab": {
        "auth_url": "https://gitlab.com/oauth/authorize",
        "token_url": "https://gitlab.com/oauth/token",
        "default_scopes": "api,read_user,read_repository"
    },
    "bitbucket": {
        "auth_url": "https://bitbucket.org/site/oauth2/authorize",
        "token_url": "https://bitbucket.org/site/oauth2/access_token",
        "default_scopes": "repository,account"
    }
}


# HTML Template
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Git Service Tester</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0d1117; color: #c9d1d9; min-height: 100vh; }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }
        h1 { color: #58a6ff; margin-bottom: 20px; display: flex; align-items: center; gap: 10px; }
        h1 svg { width: 32px; height: 32px; }
        h2 { color: #8b949e; font-size: 14px; text-transform: uppercase; margin-bottom: 10px; }
        .grid { display: grid; grid-template-columns: 350px 1fr; gap: 20px; }
        .card { background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
        .card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
        .btn { background: #238636; color: white; border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer; font-size: 14px; transition: background 0.2s; }
        .btn:hover { background: #2ea043; }
        .btn-danger { background: #da3633; }
        .btn-danger:hover { background: #f85149; }
        .btn-secondary { background: #30363d; }
        .btn-secondary:hover { background: #484f58; }
        .btn-sm { padding: 4px 10px; font-size: 12px; }
        input, select, textarea { width: 100%; padding: 8px 12px; background: #0d1117; border: 1px solid #30363d; border-radius: 6px; color: #c9d1d9; font-size: 14px; margin-bottom: 10px; }
        input:focus, select:focus, textarea:focus { outline: none; border-color: #58a6ff; }
        label { display: block; font-size: 12px; color: #8b949e; margin-bottom: 4px; }
        .cred-item { display: flex; justify-content: space-between; align-items: center; padding: 10px; background: #0d1117; border-radius: 6px; margin-bottom: 8px; }
        .cred-item.selected { border: 2px solid #58a6ff; }
        .cred-name { font-weight: 500; }
        .cred-provider { font-size: 12px; color: #8b949e; }
        .provider-badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 11px; font-weight: 500; }
        .provider-github { background: #238636; }
        .provider-gitlab { background: #fc6d26; }
        .provider-bitbucket { background: #0052cc; }
        .methods-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 8px; }
        .method-btn { text-align: left; padding: 12px; background: #21262d; border: 1px solid #30363d; }
        .method-btn:hover { background: #30363d; border-color: #58a6ff; }
        .method-btn.active { border-color: #58a6ff; background: #1f6feb22; }
        .method-name { font-weight: 500; color: #58a6ff; }
        .method-desc { font-size: 11px; color: #8b949e; margin-top: 4px; }
        .params-section { margin-top: 16px; padding-top: 16px; border-top: 1px solid #30363d; }
        .result-card { margin-top: 16px; }
        .result-header { display: flex; justify-content: space-between; align-items: center; }
        .result-status { padding: 4px 12px; border-radius: 12px; font-size: 12px; font-weight: 500; }
        .result-success { background: #238636; }
        .result-error { background: #da3633; }
        .result-time { font-size: 12px; color: #8b949e; }
        pre { background: #0d1117; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 13px; max-height: 400px; overflow-y: auto; }
        .loading { display: none; align-items: center; gap: 8px; color: #8b949e; }
        .loading.active { display: flex; }
        .spinner { width: 16px; height: 16px; border: 2px solid #30363d; border-top-color: #58a6ff; border-radius: 50%; animation: spin 1s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg); } }
        .tabs { display: flex; gap: 8px; margin-bottom: 16px; }
        .tab { padding: 8px 16px; background: #21262d; border: 1px solid #30363d; border-radius: 6px; cursor: pointer; }
        .tab.active { background: #30363d; border-color: #58a6ff; }
        .history-item { padding: 10px; background: #0d1117; border-radius: 6px; margin-bottom: 8px; cursor: pointer; }
        .history-item:hover { background: #21262d; }
        .flex { display: flex; gap: 8px; }
        .flex-1 { flex: 1; }
        .mt-2 { margin-top: 8px; }
        .mb-2 { margin-bottom: 8px; }
        .text-sm { font-size: 12px; }
        .text-muted { color: #8b949e; }
        .hidden { display: none; }
        .main-tabs { display: flex; gap: 0; margin-bottom: 20px; border-bottom: 1px solid #30363d; }
        .main-tab { padding: 12px 24px; background: transparent; border: none; border-bottom: 2px solid transparent; color: #8b949e; cursor: pointer; font-size: 14px; font-weight: 500; }
        .main-tab:hover { color: #c9d1d9; }
        .main-tab.active { color: #58a6ff; border-bottom-color: #58a6ff; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .oauth-flow-steps { display: flex; gap: 8px; align-items: center; margin: 16px 0; flex-wrap: wrap; }
        .oauth-step { display: flex; align-items: center; gap: 8px; padding: 8px 12px; background: #21262d; border-radius: 6px; font-size: 12px; }
        .oauth-step.completed { background: #238636; }
        .oauth-step.current { background: #1f6feb; }
        .oauth-step-num { width: 20px; height: 20px; border-radius: 50%; background: #30363d; display: flex; align-items: center; justify-content: center; font-weight: bold; }
        .oauth-arrow { color: #484f58; }
        .token-display { background: #0d1117; padding: 12px; border-radius: 6px; margin-top: 12px; word-break: break-all; font-family: monospace; font-size: 12px; }
        .copy-btn { background: #30363d; border: none; padding: 4px 8px; border-radius: 4px; color: #c9d1d9; cursor: pointer; font-size: 11px; margin-left: 8px; }
        .copy-btn:hover { background: #484f58; }
        .info-box { background: #161b22; border: 1px solid #30363d; border-left: 3px solid #58a6ff; padding: 12px; border-radius: 4px; margin: 12px 0; font-size: 13px; }
        .warning-box { border-left-color: #d29922; }
    </style>
</head>
<body>
    <div class="container">
        <h1>
            <svg viewBox="0 0 16 16" fill="currentColor"><path d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"></path></svg>
            Git Service Tester
        </h1>
        
        <!-- Main Tabs -->
        <div class="main-tabs">
            <button class="main-tab active" onclick="switchMainTab('api')">API Tester</button>
            <button class="main-tab" onclick="switchMainTab('oauth')">OAuth Tester</button>
        </div>
        
        <!-- API Tester Tab -->
        <div id="api-tab" class="tab-content active">
        <div class="grid">
            <!-- Left Panel: Credentials -->
            <div>
                <div class="card">
                    <div class="card-header">
                        <h2>Credentials</h2>
                        <div class="flex">
                            <button class="btn btn-sm" onclick="showAddCredential()">+ Token</button>
                            <button class="btn btn-sm" style="background:#1f6feb" onclick="showOAuthLogin()">🔑 OAuth</button>
                        </div>
                    </div>
                    <div id="credentials-list"></div>
                </div>
                
                <div class="card hidden" id="oauth-login-form">
                    <h2>Add via OAuth</h2>
                    <div class="info-box" style="margin-bottom:12px">
                        Authenticate with your Git provider using OAuth. Enter your OAuth App credentials below.
                    </div>
                    <label>Provider</label>
                    <select id="oauth-login-provider" onchange="updateOAuthLoginDefaults()">
                        <option value="github">GitHub</option>
                        <option value="gitlab">GitLab</option>
                        <option value="bitbucket">Bitbucket</option>
                    </select>
                    <label>Client ID *</label>
                    <input type="text" id="oauth-login-client-id" placeholder="Ov23li...">
                    <label>Client Secret *</label>
                    <input type="password" id="oauth-login-client-secret" placeholder="client_secret_xxxx">
                    <label>Scopes (optional)</label>
                    <input type="text" id="oauth-login-scopes" placeholder="repo,user">
                    <div class="flex mt-2">
                        <button class="btn flex-1" onclick="startQuickOAuth()">🔐 Authenticate with OAuth</button>
                        <button class="btn btn-secondary" onclick="hideOAuthLogin()">Cancel</button>
                    </div>
                </div>
                
                <div class="card hidden" id="add-credential-form">
                    <h2>Add Credential</h2>
                    <label>Name</label>
                    <input type="text" id="cred-name" placeholder="My GitHub Token">
                    <label>Provider</label>
                    <select id="cred-provider">
                        <option value="github">GitHub</option>
                        <option value="gitlab">GitLab</option>
                        <option value="bitbucket">Bitbucket</option>
                    </select>
                    <label>Token / PAT</label>
                    <input type="password" id="cred-token" placeholder="ghp_xxxx...">
                    <label>Base URL (optional)</label>
                    <input type="text" id="cred-baseurl" placeholder="https://api.github.com">
                    <label>Username (optional)</label>
                    <input type="text" id="cred-username" placeholder="username">
                    <div class="flex mt-2">
                        <button class="btn flex-1" onclick="saveCredential()">Save</button>
                        <button class="btn btn-secondary" onclick="hideAddCredential()">Cancel</button>
                    </div>
                </div>
                
                <div class="card">
                    <h2>Test History</h2>
                    <div id="history-list"></div>
                </div>
            </div>
            
            <!-- Right Panel: Testing -->
            <div>
                <div class="card">
                    <h2>Select Method to Test</h2>
                    <div class="methods-grid" id="methods-grid"></div>
                </div>
                
                <div class="card hidden" id="params-card">
                    <h2>Parameters for <span id="method-title"></span></h2>
                    <div id="params-form"></div>
                    <div class="flex mt-2">
                        <button class="btn flex-1" onclick="runTest()">
                            <span id="run-btn-text">Run Test</span>
                        </button>
                        <div class="loading" id="loading">
                            <div class="spinner"></div>
                            <span>Running...</span>
                        </div>
                    </div>
                </div>
                
                <div class="card hidden" id="result-card">
                    <div class="result-header">
                        <h2>Result</h2>
                        <div>
                            <span class="result-status" id="result-status"></span>
                            <span class="result-time" id="result-time"></span>
                        </div>
                    </div>
                    <pre id="result-data"></pre>
                </div>
            </div>
        </div>
        </div>
        
        <!-- OAuth Tester Tab -->
        <div id="oauth-tab" class="tab-content">
            <div class="grid">
                <!-- Left Panel: OAuth Apps -->
                <div>
                    <div class="card">
                        <div class="card-header">
                            <h2>OAuth Apps</h2>
                            <button class="btn btn-sm" onclick="showAddOAuthApp()">+ Add</button>
                        </div>
                        <div id="oauth-apps-list"></div>
                    </div>
                    
                    <div class="card hidden" id="add-oauth-form">
                        <h2>Add OAuth App</h2>
                        <label>Name</label>
                        <input type="text" id="oauth-name" placeholder="My GitHub OAuth App">
                        <label>Provider</label>
                        <select id="oauth-provider" onchange="updateOAuthDefaults()">
                            <option value="github">GitHub</option>
                            <option value="gitlab">GitLab</option>
                            <option value="bitbucket">Bitbucket</option>
                        </select>
                        <label>Client ID</label>
                        <input type="text" id="oauth-client-id" placeholder="Ov23li...">
                        <label>Client Secret</label>
                        <input type="password" id="oauth-client-secret" placeholder="client_secret_xxxx">
                        <label>Redirect URI</label>
                        <input type="text" id="oauth-redirect-uri" placeholder="http://localhost:8888/oauth/callback">
                        <label>Scopes (comma-separated)</label>
                        <input type="text" id="oauth-scopes" placeholder="repo,user">
                        <label>Auth URL (optional, for enterprise)</label>
                        <input type="text" id="oauth-auth-url" placeholder="https://github.com/login/oauth/authorize">
                        <label>Token URL (optional, for enterprise)</label>
                        <input type="text" id="oauth-token-url" placeholder="https://github.com/login/oauth/access_token">
                        <div class="flex mt-2">
                            <button class="btn flex-1" onclick="saveOAuthApp()">Save</button>
                            <button class="btn btn-secondary" onclick="hideAddOAuthApp()">Cancel</button>
                        </div>
                    </div>
                    
                    <div class="card">
                        <h2>OAuth Tokens</h2>
                        <div id="oauth-tokens-list"></div>
                    </div>
                </div>
                
                <!-- Right Panel: OAuth Flow -->
                <div>
                    <div class="card">
                        <h2>OAuth Flow Tester</h2>
                        <div class="info-box">
                            <strong>How it works:</strong><br>
                            1. Select an OAuth app configuration<br>
                            2. Click "Start OAuth Flow" to open the provider's authorization page<br>
                            3. After authorizing, you'll be redirected back with an access token<br>
                            4. Use the token to test API methods
                        </div>
                        
                        <div class="oauth-flow-steps" id="oauth-flow-steps">
                            <div class="oauth-step" id="step-1">
                                <span class="oauth-step-num">1</span>
                                <span>Select App</span>
                            </div>
                            <span class="oauth-arrow">→</span>
                            <div class="oauth-step" id="step-2">
                                <span class="oauth-step-num">2</span>
                                <span>Authorize</span>
                            </div>
                            <span class="oauth-arrow">→</span>
                            <div class="oauth-step" id="step-3">
                                <span class="oauth-step-num">3</span>
                                <span>Get Token</span>
                            </div>
                            <span class="oauth-arrow">→</span>
                            <div class="oauth-step" id="step-4">
                                <span class="oauth-step-num">4</span>
                                <span>Test API</span>
                            </div>
                        </div>
                        
                        <div id="oauth-selected-app" class="hidden">
                            <label>Selected OAuth App</label>
                            <div class="cred-item">
                                <div>
                                    <div class="cred-name" id="selected-oauth-name"></div>
                                    <span class="provider-badge" id="selected-oauth-provider"></span>
                                </div>
                            </div>
                            
                            <label>Authorization URL Preview</label>
                            <div class="token-display" id="auth-url-preview" style="font-size: 11px;"></div>
                            
                            <div class="flex mt-2">
                                <button class="btn flex-1" onclick="startOAuthFlow()">
                                    Start OAuth Flow →
                                </button>
                            </div>
                        </div>
                        
                        <div id="oauth-no-selection" class="text-muted">
                            Select an OAuth app from the left panel to start testing.
                        </div>
                    </div>
                    
                    <div class="card hidden" id="oauth-result-card">
                        <div class="result-header">
                            <h2>OAuth Result</h2>
                            <span class="result-status" id="oauth-result-status"></span>
                        </div>
                        <div id="oauth-result-content"></div>
                    </div>
                    
                    <div class="card hidden" id="oauth-token-test-card">
                        <h2>Test OAuth Token</h2>
                        <p class="text-muted mb-2">Use the obtained token to test API methods</p>
                        <div class="flex">
                            <button class="btn flex-1" onclick="testOAuthToken('authenticate')">Test Authentication</button>
                            <button class="btn btn-secondary flex-1" onclick="testOAuthToken('get_user')">Get User Info</button>
                            <button class="btn btn-secondary flex-1" onclick="testOAuthToken('list_repos')">List Repos</button>
                        </div>
                        <div id="oauth-test-result" class="hidden mt-2">
                            <pre id="oauth-test-data"></pre>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        let selectedCredential = null;
        let selectedMethod = null;
        
        const methods = [
            { name: 'authenticate', desc: 'Verify token is valid', params: [] },
            { name: 'get_authenticated_user', desc: 'Get current user info', params: [] },
            { name: 'list_repositories', desc: 'List all accessible repos', params: [] },
            { name: 'list_branches', desc: 'List branches in a repo', params: [{ name: 'repo', placeholder: 'owner/repo', required: true }] },
            { name: 'fetch_files', desc: 'List files in a path', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'branch', placeholder: 'main', required: true },
                { name: 'path', placeholder: 'src/', required: false }
            ]},
            { name: 'get_file_content', desc: 'Get file content', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'branch', placeholder: 'main', required: true },
                { name: 'path', placeholder: 'README.md', required: true }
            ]},
            { name: 'create_branch', desc: 'Create a new branch', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'branch_name', placeholder: 'feature/new-branch', required: true },
                { name: 'from_branch', placeholder: 'main', required: true }
            ]},
            { name: 'commit_files', desc: 'Commit file changes', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'branch', placeholder: 'main', required: true },
                { name: 'file_path', placeholder: 'test.txt', required: true },
                { name: 'file_content', placeholder: 'File content here...', required: true, textarea: true },
                { name: 'commit_message', placeholder: 'Update test.txt', required: true }
            ]},
            { name: 'list_pull_requests', desc: 'List PRs/MRs', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'state', placeholder: 'open', required: false }
            ]},
            { name: 'create_pull_request', desc: 'Create a PR/MR', params: [
                { name: 'repo', placeholder: 'owner/repo', required: true },
                { name: 'title', placeholder: 'PR Title', required: true },
                { name: 'body', placeholder: 'PR Description', required: false, textarea: true },
                { name: 'source_branch', placeholder: 'feature/branch', required: true },
                { name: 'target_branch', placeholder: 'main', required: true }
            ]}
        ];
        
        // Initialize
        document.addEventListener('DOMContentLoaded', () => {
            loadCredentials();
            renderMethods();
            loadHistory();
        });
        
        function renderMethods() {
            const grid = document.getElementById('methods-grid');
            grid.innerHTML = methods.map(m => `
                <button class="btn method-btn" data-method="${m.name}" onclick="selectMethod('${m.name}')">
                    <div class="method-name">${m.name}</div>
                    <div class="method-desc">${m.desc}</div>
                </button>
            `).join('');
        }
        
        function selectMethod(name) {
            if (!selectedCredential) {
                alert('Please select a credential first');
                return;
            }
            
            selectedMethod = methods.find(m => m.name === name);
            
            // Update UI
            document.querySelectorAll('.method-btn').forEach(b => b.classList.remove('active'));
            document.querySelector(`[data-method="${name}"]`).classList.add('active');
            
            // Show params card
            const paramsCard = document.getElementById('params-card');
            paramsCard.classList.remove('hidden');
            document.getElementById('method-title').textContent = name;
            
            // Render params form
            const form = document.getElementById('params-form');
            if (selectedMethod.params.length === 0) {
                form.innerHTML = '<p class="text-muted">No parameters required</p>';
            } else {
                form.innerHTML = selectedMethod.params.map(p => `
                    <label>${p.name}${p.required ? ' *' : ''}</label>
                    ${p.textarea 
                        ? `<textarea id="param-${p.name}" placeholder="${p.placeholder}" rows="3"></textarea>`
                        : `<input type="text" id="param-${p.name}" placeholder="${p.placeholder}">`
                    }
                `).join('');
            }
            
            // Hide result
            document.getElementById('result-card').classList.add('hidden');
        }
        
        async function loadCredentials() {
            const res = await fetch('/api/credentials');
            const creds = await res.json();
            
            const list = document.getElementById('credentials-list');
            if (creds.length === 0) {
                list.innerHTML = '<p class="text-muted">No credentials. Add one to start testing.</p>';
                return;
            }
            
            list.innerHTML = creds.map(c => `
                <div class="cred-item ${selectedCredential?.id === c.id ? 'selected' : ''}" onclick="selectCredential('${c.id}')">
                    <div>
                        <div class="cred-name">${c.name}</div>
                        <span class="provider-badge provider-${c.provider}">${c.provider}</span>
                    </div>
                    <button class="btn btn-danger btn-sm" onclick="event.stopPropagation(); deleteCredential('${c.id}')">×</button>
                </div>
            `).join('');
        }
        
        function selectCredential(id) {
            fetch('/api/credentials').then(r => r.json()).then(creds => {
                selectedCredential = creds.find(c => c.id === id);
                loadCredentials();
            });
        }
        
        function showAddCredential() {
            document.getElementById('add-credential-form').classList.remove('hidden');
        }
        
        function hideAddCredential() {
            document.getElementById('add-credential-form').classList.add('hidden');
        }
        
        async function saveCredential() {
            const data = {
                name: document.getElementById('cred-name').value,
                provider: document.getElementById('cred-provider').value,
                token: document.getElementById('cred-token').value,
                base_url: document.getElementById('cred-baseurl').value || null,
                username: document.getElementById('cred-username').value || null
            };
            
            if (!data.name || !data.token) {
                alert('Name and Token are required');
                return;
            }
            
            await fetch('/api/credentials', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            
            hideAddCredential();
            loadCredentials();
            
            // Clear form
            document.getElementById('cred-name').value = '';
            document.getElementById('cred-token').value = '';
            document.getElementById('cred-baseurl').value = '';
            document.getElementById('cred-username').value = '';
        }
        
        async function deleteCredential(id) {
            if (!confirm('Delete this credential?')) return;
            await fetch(`/api/credentials/${id}`, { method: 'DELETE' });
            if (selectedCredential?.id === id) selectedCredential = null;
            loadCredentials();
        }
        
        async function runTest() {
            if (!selectedCredential || !selectedMethod) {
                alert('Select a credential and method first');
                return;
            }
            
            // Collect params
            const params = {};
            for (const p of selectedMethod.params) {
                const value = document.getElementById(`param-${p.name}`)?.value;
                if (p.required && !value) {
                    alert(`${p.name} is required`);
                    return;
                }
                if (value) params[p.name] = value;
            }
            
            // Show loading
            document.getElementById('loading').classList.add('active');
            document.getElementById('run-btn-text').textContent = '';
            
            try {
                const res = await fetch('/api/test', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        credential_id: selectedCredential.id,
                        method: selectedMethod.name,
                        params: params
                    })
                });
                
                const result = await res.json();
                
                // Show result
                const resultCard = document.getElementById('result-card');
                resultCard.classList.remove('hidden');
                
                const statusEl = document.getElementById('result-status');
                statusEl.textContent = result.success ? 'SUCCESS' : 'ERROR';
                statusEl.className = 'result-status ' + (result.success ? 'result-success' : 'result-error');
                
                document.getElementById('result-time').textContent = `${result.execution_time_ms}ms`;
                document.getElementById('result-data').textContent = JSON.stringify(
                    result.success ? result.data : { error: result.error },
                    null, 2
                );
                
                loadHistory();
            } catch (e) {
                alert('Error: ' + e.message);
            } finally {
                document.getElementById('loading').classList.remove('active');
                document.getElementById('run-btn-text').textContent = 'Run Test';
            }
        }
        
        async function loadHistory() {
            const res = await fetch('/api/history?limit=10');
            const history = await res.json();
            
            const list = document.getElementById('history-list');
            if (history.length === 0) {
                list.innerHTML = '<p class="text-muted">No test history yet</p>';
                return;
            }
            
            list.innerHTML = history.map(h => `
                <div class="history-item" onclick="showHistoryResult('${h.id}')">
                    <div class="flex">
                        <span class="result-status ${h.success ? 'result-success' : 'result-error'}" style="font-size:10px">${h.success ? '✓' : '✗'}</span>
                        <span class="method-name">${h.method_name}</span>
                    </div>
                    <div class="text-sm text-muted">${h.execution_time_ms}ms • ${new Date(h.created_at).toLocaleTimeString()}</div>
                </div>
            `).join('');
        }
        
        async function showHistoryResult(id) {
            const res = await fetch(`/api/history/${id}`);
            const result = await res.json();
            
            const resultCard = document.getElementById('result-card');
            resultCard.classList.remove('hidden');
            
            const statusEl = document.getElementById('result-status');
            statusEl.textContent = result.success ? 'SUCCESS' : 'ERROR';
            statusEl.className = 'result-status ' + (result.success ? 'result-success' : 'result-error');
            
            document.getElementById('result-time').textContent = `${result.execution_time_ms}ms`;
            document.getElementById('result-data').textContent = result.success 
                ? result.response_data 
                : result.error_message;
        }
        
        // ===== Quick OAuth Login Functions =====
        let pendingQuickOAuth = null;
        
        function showOAuthLogin() {
            document.getElementById('oauth-login-form').classList.remove('hidden');
            document.getElementById('add-credential-form').classList.add('hidden');
            updateOAuthLoginDefaults();
        }
        
        function hideOAuthLogin() {
            document.getElementById('oauth-login-form').classList.add('hidden');
        }
        
        function updateOAuthLoginDefaults() {
            const provider = document.getElementById('oauth-login-provider').value;
            const defaults = {
                github: 'repo,user,read:org',
                gitlab: 'api,read_user,read_repository',
                bitbucket: 'repository,account'
            };
            document.getElementById('oauth-login-scopes').value = defaults[provider] || '';
        }
        
        async function startQuickOAuth() {
            const provider = document.getElementById('oauth-login-provider').value;
            const clientId = document.getElementById('oauth-login-client-id').value;
            const clientSecret = document.getElementById('oauth-login-client-secret').value;
            const scopes = document.getElementById('oauth-login-scopes').value;
            
            if (!clientId || !clientSecret) {
                alert('Client ID and Client Secret are required');
                return;
            }
            
            // Save OAuth config first
            const res = await fetch('/api/oauth/configs', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    name: `${provider.charAt(0).toUpperCase() + provider.slice(1)} OAuth`,
                    provider: provider,
                    client_id: clientId,
                    client_secret: clientSecret,
                    redirect_uri: window.location.origin + '/oauth/callback',
                    scopes: scopes
                })
            });
            
            const config = await res.json();
            pendingQuickOAuth = { configId: config.id, provider: provider };
            
            // Build and open auth URL
            const authUrls = {
                github: 'https://github.com/login/oauth/authorize',
                gitlab: 'https://gitlab.com/oauth/authorize',
                bitbucket: 'https://bitbucket.org/site/oauth2/authorize'
            };
            
            let authUrl = `${authUrls[provider]}?client_id=${clientId}&redirect_uri=${encodeURIComponent(window.location.origin + '/oauth/callback')}&state=${config.id}`;
            
            if (provider === 'github') {
                authUrl += `&scope=${encodeURIComponent(scopes.replace(/,/g, ' '))}`;
            } else if (provider === 'gitlab') {
                authUrl += `&response_type=code&scope=${encodeURIComponent(scopes.replace(/,/g, ' '))}`;
            } else if (provider === 'bitbucket') {
                authUrl += `&response_type=code`;
            }
            
            window.open(authUrl, '_blank', 'width=600,height=700');
            hideOAuthLogin();
            
            // Clear form
            document.getElementById('oauth-login-client-id').value = '';
            document.getElementById('oauth-login-client-secret').value = '';
        }
        
        // Check for OAuth callback on page load
        async function checkQuickOAuthCallback() {
            const urlParams = new URLSearchParams(window.location.search);
            const code = urlParams.get('code');
            const state = urlParams.get('state');
            
            if (code && state) {
                try {
                    const res = await fetch('/api/oauth/exchange', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ code, state })
                    });
                    
                    const result = await res.json();
                    
                    if (result.success) {
                        // Get provider from config
                        const configRes = await fetch('/api/oauth/configs');
                        const configs = await configRes.json();
                        const config = configs.find(c => c.id === state);
                        
                        // Create credential from OAuth token
                        await fetch('/api/credentials', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                name: `${config?.name || 'OAuth'} Token`,
                                provider: config?.provider || 'github',
                                token: result.token.access_token
                            })
                        });
                        
                        alert('✅ OAuth authentication successful! Credential added.');
                        loadCredentials();
                    } else {
                        alert('OAuth failed: ' + result.error);
                    }
                } catch (e) {
                    alert('OAuth error: ' + e.message);
                }
                
                window.history.replaceState({}, '', window.location.pathname);
            }
        }
        
        // Run on page load
        document.addEventListener('DOMContentLoaded', () => {
            checkQuickOAuthCallback();
        });
        
        // ===== OAuth Functions =====
        let selectedOAuthApp = null;
        let currentOAuthToken = null;
        
        const oauthProviderDefaults = {
            github: { scopes: 'repo,user,read:org', authUrl: 'https://github.com/login/oauth/authorize', tokenUrl: 'https://github.com/login/oauth/access_token' },
            gitlab: { scopes: 'api,read_user,read_repository', authUrl: 'https://gitlab.com/oauth/authorize', tokenUrl: 'https://gitlab.com/oauth/token' },
            bitbucket: { scopes: 'repository,account', authUrl: 'https://bitbucket.org/site/oauth2/authorize', tokenUrl: 'https://bitbucket.org/site/oauth2/access_token' }
        };
        
        function switchMainTab(tab) {
            document.querySelectorAll('.main-tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            document.querySelector(`[onclick="switchMainTab('${tab}')"]`).classList.add('active');
            document.getElementById(`${tab}-tab`).classList.add('active');
            
            if (tab === 'oauth') {
                loadOAuthApps();
                loadOAuthTokens();
                checkOAuthCallback();
            }
        }
        
        function updateOAuthDefaults() {
            const provider = document.getElementById('oauth-provider').value;
            const defaults = oauthProviderDefaults[provider];
            document.getElementById('oauth-scopes').value = defaults.scopes;
            document.getElementById('oauth-auth-url').placeholder = defaults.authUrl;
            document.getElementById('oauth-token-url').placeholder = defaults.tokenUrl;
            document.getElementById('oauth-redirect-uri').value = window.location.origin + '/oauth/callback';
        }
        
        async function loadOAuthApps() {
            const res = await fetch('/api/oauth/configs');
            const apps = await res.json();
            
            const list = document.getElementById('oauth-apps-list');
            if (apps.length === 0) {
                list.innerHTML = '<p class="text-muted">No OAuth apps. Add one to start testing.</p>';
                return;
            }
            
            list.innerHTML = apps.map(a => `
                <div class="cred-item ${selectedOAuthApp?.id === a.id ? 'selected' : ''}" onclick="selectOAuthApp('${a.id}')">
                    <div>
                        <div class="cred-name">${a.name}</div>
                        <span class="provider-badge provider-${a.provider}">${a.provider}</span>
                    </div>
                    <button class="btn btn-danger btn-sm" onclick="event.stopPropagation(); deleteOAuthApp('${a.id}')">×</button>
                </div>
            `).join('');
        }
        
        async function loadOAuthTokens() {
            const res = await fetch('/api/oauth/tokens');
            const tokens = await res.json();
            
            const list = document.getElementById('oauth-tokens-list');
            if (tokens.length === 0) {
                list.innerHTML = '<p class="text-muted">No OAuth tokens yet. Complete an OAuth flow to get one.</p>';
                return;
            }
            
            list.innerHTML = tokens.map(t => `
                <div class="cred-item" onclick="selectOAuthToken('${t.id}')">
                    <div>
                        <div class="cred-name text-sm">${t.access_token.substring(0, 20)}...</div>
                        <div class="text-muted text-sm">${new Date(t.created_at).toLocaleString()}</div>
                    </div>
                    <button class="btn btn-secondary btn-sm" onclick="event.stopPropagation(); copyToken('${t.access_token}')">Copy</button>
                </div>
            `).join('');
        }
        
        function selectOAuthApp(id) {
            fetch('/api/oauth/configs').then(r => r.json()).then(apps => {
                selectedOAuthApp = apps.find(a => a.id === id);
                loadOAuthApps();
                updateOAuthFlowUI();
            });
        }
        
        function updateOAuthFlowUI() {
            if (selectedOAuthApp) {
                document.getElementById('oauth-selected-app').classList.remove('hidden');
                document.getElementById('oauth-no-selection').classList.add('hidden');
                document.getElementById('selected-oauth-name').textContent = selectedOAuthApp.name;
                
                const providerBadge = document.getElementById('selected-oauth-provider');
                providerBadge.textContent = selectedOAuthApp.provider;
                providerBadge.className = `provider-badge provider-${selectedOAuthApp.provider}`;
                
                // Build auth URL preview
                const authUrl = buildAuthUrl(selectedOAuthApp);
                document.getElementById('auth-url-preview').textContent = authUrl;
                
                // Update step indicator
                document.getElementById('step-1').classList.add('completed');
            } else {
                document.getElementById('oauth-selected-app').classList.add('hidden');
                document.getElementById('oauth-no-selection').classList.remove('hidden');
            }
        }
        
        function buildAuthUrl(app) {
            const defaults = oauthProviderDefaults[app.provider];
            const authUrl = app.auth_url || defaults.authUrl;
            const redirectUri = app.redirect_uri || (window.location.origin + '/oauth/callback');
            const scopes = app.scopes || defaults.scopes;
            const state = app.id;
            
            let url = `${authUrl}?client_id=${app.client_id}&redirect_uri=${encodeURIComponent(redirectUri)}&state=${state}`;
            
            if (app.provider === 'github') {
                url += `&scope=${encodeURIComponent(scopes.replace(/,/g, ' '))}`;
            } else if (app.provider === 'gitlab') {
                url += `&response_type=code&scope=${encodeURIComponent(scopes.replace(/,/g, ' '))}`;
            } else if (app.provider === 'bitbucket') {
                url += `&response_type=code`;
            }
            
            return url;
        }
        
        function startOAuthFlow() {
            if (!selectedOAuthApp) {
                alert('Please select an OAuth app first');
                return;
            }
            
            const authUrl = buildAuthUrl(selectedOAuthApp);
            document.getElementById('step-2').classList.add('current');
            
            // Open in new window or redirect
            window.open(authUrl, '_blank', 'width=600,height=700');
        }
        
        async function checkOAuthCallback() {
            const urlParams = new URLSearchParams(window.location.search);
            const code = urlParams.get('code');
            const state = urlParams.get('state');
            const error = urlParams.get('error');
            
            if (error) {
                showOAuthResult(false, { error: error, description: urlParams.get('error_description') });
                window.history.replaceState({}, '', window.location.pathname);
                return;
            }
            
            if (code && state) {
                // Exchange code for token
                document.getElementById('step-2').classList.add('completed');
                document.getElementById('step-3').classList.add('current');
                
                try {
                    const res = await fetch('/api/oauth/exchange', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ code, state })
                    });
                    
                    const result = await res.json();
                    
                    if (result.success) {
                        currentOAuthToken = result.token;
                        document.getElementById('step-3').classList.remove('current');
                        document.getElementById('step-3').classList.add('completed');
                        showOAuthResult(true, result.token);
                        loadOAuthTokens();
                    } else {
                        showOAuthResult(false, { error: result.error });
                    }
                } catch (e) {
                    showOAuthResult(false, { error: e.message });
                }
                
                window.history.replaceState({}, '', window.location.pathname);
            }
        }
        
        function showOAuthResult(success, data) {
            const card = document.getElementById('oauth-result-card');
            card.classList.remove('hidden');
            
            const status = document.getElementById('oauth-result-status');
            status.textContent = success ? 'SUCCESS' : 'ERROR';
            status.className = 'result-status ' + (success ? 'result-success' : 'result-error');
            
            const content = document.getElementById('oauth-result-content');
            if (success) {
                content.innerHTML = `
                    <div class="token-display">
                        <strong>Access Token:</strong><br>
                        ${data.access_token}
                        <button class="copy-btn" onclick="copyToken('${data.access_token}')">Copy</button>
                    </div>
                    ${data.refresh_token ? `<div class="token-display mt-2"><strong>Refresh Token:</strong><br>${data.refresh_token}</div>` : ''}
                    ${data.scope ? `<div class="text-sm text-muted mt-2">Scopes: ${data.scope}</div>` : ''}
                    ${data.expires_in ? `<div class="text-sm text-muted">Expires in: ${data.expires_in}s</div>` : ''}
                `;
                document.getElementById('oauth-token-test-card').classList.remove('hidden');
            } else {
                content.innerHTML = `<pre>${JSON.stringify(data, null, 2)}</pre>`;
            }
        }
        
        function copyToken(token) {
            navigator.clipboard.writeText(token);
            alert('Token copied to clipboard!');
        }
        
        function selectOAuthToken(id) {
            fetch('/api/oauth/tokens').then(r => r.json()).then(tokens => {
                const token = tokens.find(t => t.id === id);
                if (token) {
                    currentOAuthToken = token;
                    showOAuthResult(true, token);
                }
            });
        }
        
        async function testOAuthToken(method) {
            if (!currentOAuthToken) {
                alert('No OAuth token available');
                return;
            }
            
            try {
                const res = await fetch('/api/oauth/test', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        token_id: currentOAuthToken.id,
                        method: method
                    })
                });
                
                const result = await res.json();
                
                document.getElementById('oauth-test-result').classList.remove('hidden');
                document.getElementById('oauth-test-data').textContent = JSON.stringify(result, null, 2);
                
                if (result.success) {
                    document.getElementById('step-4').classList.add('completed');
                }
            } catch (e) {
                alert('Error: ' + e.message);
            }
        }
        
        function showAddOAuthApp() {
            document.getElementById('add-oauth-form').classList.remove('hidden');
            updateOAuthDefaults();
        }
        
        function hideAddOAuthApp() {
            document.getElementById('add-oauth-form').classList.add('hidden');
        }
        
        async function saveOAuthApp() {
            const data = {
                name: document.getElementById('oauth-name').value,
                provider: document.getElementById('oauth-provider').value,
                client_id: document.getElementById('oauth-client-id').value,
                client_secret: document.getElementById('oauth-client-secret').value,
                redirect_uri: document.getElementById('oauth-redirect-uri').value || null,
                scopes: document.getElementById('oauth-scopes').value || null,
                auth_url: document.getElementById('oauth-auth-url').value || null,
                token_url: document.getElementById('oauth-token-url').value || null
            };
            
            if (!data.name || !data.client_id || !data.client_secret) {
                alert('Name, Client ID, and Client Secret are required');
                return;
            }
            
            await fetch('/api/oauth/configs', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            
            hideAddOAuthApp();
            loadOAuthApps();
            
            // Clear form
            document.getElementById('oauth-name').value = '';
            document.getElementById('oauth-client-id').value = '';
            document.getElementById('oauth-client-secret').value = '';
            document.getElementById('oauth-redirect-uri').value = '';
            document.getElementById('oauth-scopes').value = '';
            document.getElementById('oauth-auth-url').value = '';
            document.getElementById('oauth-token-url').value = '';
        }
        
        async function deleteOAuthApp(id) {
            if (!confirm('Delete this OAuth app?')) return;
            await fetch(`/api/oauth/configs/${id}`, { method: 'DELETE' });
            if (selectedOAuthApp?.id === id) selectedOAuthApp = null;
            loadOAuthApps();
            updateOAuthFlowUI();
        }
    </script>
</body>
</html>
"""


# Routes
@app.get("/", response_class=HTMLResponse)
async def home():
    return HTML_TEMPLATE


@app.get("/api/credentials")
async def list_credentials(db: Session = Depends(get_db)):
    creds = db.query(StoredCredential).filter(StoredCredential.is_active == True).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "provider": c.provider,
            "base_url": c.base_url,
            "username": c.username,
            "created_at": c.created_at.isoformat() if c.created_at else None
        }
        for c in creds
    ]


@app.post("/api/credentials")
async def create_credential(cred: CredentialCreate, db: Session = Depends(get_db)):
    new_cred = StoredCredential(
        id=str(uuid4()),
        name=cred.name,
        provider=cred.provider,
        token=cred.token,
        base_url=cred.base_url,
        username=cred.username
    )
    db.add(new_cred)
    db.commit()
    return {"id": new_cred.id, "message": "Credential created"}


@app.delete("/api/credentials/{cred_id}")
async def delete_credential(cred_id: str, db: Session = Depends(get_db)):
    cred = db.query(StoredCredential).filter(StoredCredential.id == cred_id).first()
    if cred:
        cred.is_active = False
        db.commit()
    return {"message": "Credential deleted"}


@app.post("/api/test")
async def run_test(request: TestRequest, db: Session = Depends(get_db)):
    # Get credential
    cred = db.query(StoredCredential).filter(
        StoredCredential.id == request.credential_id,
        StoredCredential.is_active == True
    ).first()
    
    if not cred:
        raise HTTPException(status_code=404, detail="Credential not found")
    
    # Create adapter
    credentials = GitCredentials(
        token=cred.token,
        base_url=cred.base_url,
        username=cred.username
    )
    
    provider = GitProvider(cred.provider)
    adapter = get_adapter(provider, credentials)
    
    # Run test
    start_time = time.time()
    success = False
    response_data = None
    error_message = None
    
    try:
        method = getattr(adapter, request.method, None)
        if not method:
            raise ValueError(f"Unknown method: {request.method}")
        
        # Call method with params
        params = request.params
        
        if request.method == "authenticate":
            result = await method()
            response_data = {"authenticated": result}
        
        elif request.method == "get_authenticated_user":
            result = await method()
            response_data = result
        
        elif request.method == "list_repositories":
            result = await method()
            response_data = [r.model_dump() for r in result]
        
        elif request.method == "list_branches":
            result = await method(repo=params["repo"])
            response_data = [b.model_dump() for b in result]
        
        elif request.method == "fetch_files":
            result = await method(
                repo=params["repo"],
                branch=params["branch"],
                path=params.get("path", "")
            )
            response_data = [f.model_dump() for f in result]
        
        elif request.method == "get_file_content":
            result = await method(
                repo=params["repo"],
                branch=params["branch"],
                path=params["path"]
            )
            response_data = result.model_dump()
        
        elif request.method == "create_branch":
            result = await method(
                repo=params["repo"],
                branch_name=params["branch_name"],
                from_branch=params["from_branch"]
            )
            response_data = result.model_dump()
        
        elif request.method == "commit_files":
            files = [FileCommitRequest(
                path=params["file_path"],
                content=params["file_content"]
            )]
            result = await method(
                repo=params["repo"],
                branch=params["branch"],
                files=files,
                commit_message=params["commit_message"]
            )
            response_data = result.model_dump()
        
        elif request.method == "list_pull_requests":
            result = await method(
                repo=params["repo"],
                state=params.get("state", "open")
            )
            response_data = [pr.model_dump() for pr in result]
        
        elif request.method == "create_pull_request":
            result = await method(
                repo=params["repo"],
                title=params["title"],
                body=params.get("body", ""),
                source_branch=params["source_branch"],
                target_branch=params["target_branch"]
            )
            response_data = result.model_dump()
        
        else:
            raise ValueError(f"Method {request.method} not implemented in tester")
        
        success = True
        
    except GitProviderError as e:
        error_message = f"{e.message} (status: {e.status_code})"
    except Exception as e:
        error_message = str(e)
    finally:
        await adapter.close()
    
    execution_time = int((time.time() - start_time) * 1000)
    
    # Save test result
    test_result = TestResult(
        id=str(uuid4()),
        credential_id=request.credential_id,
        method_name=request.method,
        success=success,
        response_data=json.dumps(response_data, default=str) if response_data else None,
        error_message=error_message,
        execution_time_ms=str(execution_time)
    )
    db.add(test_result)
    db.commit()
    
    return {
        "success": success,
        "data": response_data,
        "error": error_message,
        "execution_time_ms": execution_time
    }


@app.get("/api/history")
async def get_history(limit: int = 20, db: Session = Depends(get_db)):
    results = db.query(TestResult).order_by(TestResult.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "method_name": r.method_name,
            "success": r.success,
            "execution_time_ms": r.execution_time_ms,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in results
    ]


@app.get("/api/history/{result_id}")
async def get_history_detail(result_id: str, db: Session = Depends(get_db)):
    result = db.query(TestResult).filter(TestResult.id == result_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    
    return {
        "id": result.id,
        "method_name": result.method_name,
        "success": result.success,
        "response_data": result.response_data,
        "error_message": result.error_message,
        "execution_time_ms": result.execution_time_ms,
        "created_at": result.created_at.isoformat() if result.created_at else None
    }


# ===== OAuth API Routes =====

@app.get("/api/oauth/configs")
async def list_oauth_configs(db: Session = Depends(get_db)):
    configs = db.query(OAuthConfig).filter(OAuthConfig.is_active == True).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "provider": c.provider,
            "client_id": c.client_id,
            "redirect_uri": c.redirect_uri,
            "scopes": c.scopes,
            "auth_url": c.auth_url,
            "token_url": c.token_url,
            "created_at": c.created_at.isoformat() if c.created_at else None
        }
        for c in configs
    ]


@app.post("/api/oauth/configs")
async def create_oauth_config(config: OAuthConfigCreate, db: Session = Depends(get_db)):
    new_config = OAuthConfig(
        id=str(uuid4()),
        name=config.name,
        provider=config.provider,
        client_id=config.client_id,
        client_secret=config.client_secret,
        redirect_uri=config.redirect_uri,
        scopes=config.scopes,
        auth_url=config.auth_url,
        token_url=config.token_url
    )
    db.add(new_config)
    db.commit()
    return {"id": new_config.id, "message": "OAuth config created"}


@app.delete("/api/oauth/configs/{config_id}")
async def delete_oauth_config(config_id: str, db: Session = Depends(get_db)):
    config = db.query(OAuthConfig).filter(OAuthConfig.id == config_id).first()
    if config:
        config.is_active = False
        db.commit()
    return {"message": "OAuth config deleted"}


@app.get("/api/oauth/tokens")
async def list_oauth_tokens(db: Session = Depends(get_db)):
    tokens = db.query(OAuthToken).order_by(OAuthToken.created_at.desc()).limit(20).all()
    return [
        {
            "id": t.id,
            "oauth_config_id": t.oauth_config_id,
            "access_token": t.access_token,
            "refresh_token": t.refresh_token,
            "token_type": t.token_type,
            "expires_in": t.expires_in,
            "scope": t.scope,
            "created_at": t.created_at.isoformat() if t.created_at else None
        }
        for t in tokens
    ]


class OAuthExchangeRequest(BaseModel):
    code: str
    state: str  # state contains the oauth_config_id


@app.post("/api/oauth/exchange")
async def exchange_oauth_code(request: OAuthExchangeRequest, db: Session = Depends(get_db)):
    """Exchange authorization code for access token."""
    import httpx
    
    # Get OAuth config using state (which is the config id)
    config = db.query(OAuthConfig).filter(
        OAuthConfig.id == request.state,
        OAuthConfig.is_active == True
    ).first()
    
    if not config:
        return {"success": False, "error": "OAuth config not found"}
    
    # Determine token URL
    provider_defaults = OAUTH_PROVIDERS.get(config.provider, {})
    token_url = config.token_url or provider_defaults.get("token_url")
    redirect_uri = config.redirect_uri or "http://localhost:8888/oauth/callback"
    
    try:
        async with httpx.AsyncClient() as client:
            # Prepare token exchange request
            if config.provider == "github":
                response = await client.post(
                    token_url,
                    data={
                        "client_id": config.client_id,
                        "client_secret": config.client_secret,
                        "code": request.code,
                        "redirect_uri": redirect_uri
                    },
                    headers={"Accept": "application/json"}
                )
            elif config.provider == "gitlab":
                response = await client.post(
                    token_url,
                    data={
                        "client_id": config.client_id,
                        "client_secret": config.client_secret,
                        "code": request.code,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code"
                    }
                )
            elif config.provider == "bitbucket":
                # Bitbucket uses Basic Auth for token exchange
                import base64
                auth_string = base64.b64encode(
                    f"{config.client_id}:{config.client_secret}".encode()
                ).decode()
                response = await client.post(
                    token_url,
                    data={
                        "code": request.code,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code"
                    },
                    headers={"Authorization": f"Basic {auth_string}"}
                )
            else:
                return {"success": False, "error": f"Unsupported provider: {config.provider}"}
            
            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"Token exchange failed: {response.text}"
                }
            
            token_data = response.json()
            
            # Check for error in response
            if "error" in token_data:
                return {
                    "success": False,
                    "error": token_data.get("error_description", token_data.get("error"))
                }
            
            # Save token
            new_token = OAuthToken(
                id=str(uuid4()),
                oauth_config_id=config.id,
                access_token=token_data.get("access_token"),
                refresh_token=token_data.get("refresh_token"),
                token_type=token_data.get("token_type"),
                expires_in=str(token_data.get("expires_in", "")),
                scope=token_data.get("scope"),
                raw_response=json.dumps(token_data)
            )
            db.add(new_token)
            db.commit()
            
            return {
                "success": True,
                "token": {
                    "id": new_token.id,
                    "access_token": new_token.access_token,
                    "refresh_token": new_token.refresh_token,
                    "token_type": new_token.token_type,
                    "expires_in": new_token.expires_in,
                    "scope": new_token.scope
                }
            }
            
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/oauth/callback", response_class=HTMLResponse)
async def oauth_callback(request: Request):
    """OAuth callback handler - redirects to main page with code."""
    params = dict(request.query_params)
    query_string = "&".join(f"{k}={v}" for k, v in params.items())
    
    # Redirect to main page with OAuth tab active
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>OAuth Callback</title>
        <script>
            // Redirect to main page with query params
            window.location.href = '/?{query_string}#oauth';
        </script>
    </head>
    <body>
        <p>Processing OAuth callback... Redirecting...</p>
    </body>
    </html>
    """


class OAuthTestRequest(BaseModel):
    token_id: str
    method: str


@app.post("/api/oauth/test")
async def test_oauth_token(request: OAuthTestRequest, db: Session = Depends(get_db)):
    """Test an OAuth token by calling provider API."""
    token = db.query(OAuthToken).filter(OAuthToken.id == request.token_id).first()
    if not token:
        return {"success": False, "error": "Token not found"}
    
    config = db.query(OAuthConfig).filter(OAuthConfig.id == token.oauth_config_id).first()
    if not config:
        return {"success": False, "error": "OAuth config not found"}
    
    # Create adapter and test
    credentials = GitCredentials(
        token=token.access_token,
        base_url=config.auth_url.replace("/oauth/authorize", "/api/v4") if config.provider == "gitlab" and config.auth_url else None
    )
    
    provider = GitProvider(config.provider)
    adapter = get_adapter(provider, credentials)
    
    try:
        if request.method == "authenticate":
            result = await adapter.authenticate()
            return {"success": True, "data": {"authenticated": result}}
        elif request.method == "get_user":
            result = await adapter.get_authenticated_user()
            return {"success": True, "data": result}
        elif request.method == "list_repos":
            result = await adapter.list_repositories()
            return {"success": True, "data": [r.model_dump() for r in result[:10]]}
        else:
            return {"success": False, "error": f"Unknown method: {request.method}"}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        await adapter.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8888)
