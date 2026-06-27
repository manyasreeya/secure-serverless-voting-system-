// ==========================================================================
// CONFIGURATION & STATE
// ==========================================================================
let API_BASE = window.API_BASE || localStorage.getItem('api_endpoint') || '';

const state = {
    token: localStorage.getItem('token') || '',
    user: JSON.parse(localStorage.getItem('user')) || null,
    elections: []
};

// If API endpoint is not configured, prompt the user (helps local dev before terraform config is written)
if (!API_BASE) {
    console.warn("API_BASE not set. Please set it in config.js or store in localStorage via console: localStorage.setItem('api_endpoint', 'https://api-id.execute-api.us-east-1.amazonaws.com/prod')");
}

// ==========================================================================
// UTILITIES
// ==========================================================================
function showToast(message, type = 'info') {
    const toast = document.getElementById('toast');
    const toastMsg = document.getElementById('toast-message');
    const toastIcon = document.getElementById('toast-icon');
    
    toastMsg.textContent = message;
    
    // Set icons
    if (type === 'success') {
        toastIcon.textContent = 'check_circle_outline';
        toast.className = 'toast toast-success';
    } else if (type === 'danger') {
        toastIcon.textContent = 'error_outline';
        toast.className = 'toast toast-danger';
    } else {
        toastIcon.textContent = 'info';
        toast.className = 'toast toast-info';
    }
    
    toast.classList.remove('hidden');
    
    setTimeout(() => {
        toast.classList.add('hidden');
    }, 4000);
}

function switchView(viewName) {
    const authView = document.getElementById('auth-view');
    const dashboardView = document.getElementById('dashboard-view');
    
    if (viewName === 'auth') {
        authView.classList.remove('hidden');
        dashboardView.classList.add('hidden');
    } else if (viewName === 'dashboard') {
        authView.classList.add('hidden');
        dashboardView.classList.remove('hidden');
        renderDashboard();
    }
}

// Helper to make fetch requests with auth headers
async function apiRequest(endpoint, options = {}) {
    if (!API_BASE) {
        // Fallback: ask user for API endpoint if not set
        const inputEndpoint = prompt("Enter your API Gateway Endpoint (looks like https://xxxx.execute-api.region.amazonaws.com/prod):");
        if (inputEndpoint) {
            API_BASE = inputEndpoint.trim();
            localStorage.setItem('api_endpoint', API_BASE);
            showToast("API Endpoint saved!", "success");
        } else {
            showToast("API Endpoint is required to perform requests.", "danger");
            throw new Error("API Endpoint not set");
        }
    }

    const url = `${API_BASE}${endpoint}`;
    
    // Merge headers
    const headers = {
        'Content-Type': 'application/json',
        ...options.headers
    };
    
    if (state.token) {
        headers['Authorization'] = `Bearer ${state.token}`;
    }
    
    const fetchOptions = {
        ...options,
        headers
    };
    
    try {
        const response = await fetch(url, fetchOptions);
        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.message || `Request failed with status ${response.status}`);
        }
        
        return data;
    } catch (error) {
        console.error(`API Error on ${endpoint}:`, error);
        showToast(error.message || "Network request failed", "danger");
        throw error;
    }
}

// ==========================================================================
// SESSION MANAGEMENT
// ==========================================================================
function login(token, user) {
    state.token = token;
    state.user = user;
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(user));
    showToast(`Welcome, ${user.username}!`, 'success');
    switchView('dashboard');
}

function logout() {
    state.token = '';
    state.user = null;
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    showToast("Signed out successfully.", "info");
    switchView('auth');
}

// ==========================================================================
// UI RENDERING
// ==========================================================================
function renderDashboard() {
    if (!state.user) return;
    
    document.getElementById('user-display-name').textContent = state.user.username;
    
    const roleBadge = document.getElementById('user-role-badge');
    roleBadge.textContent = state.user.role;
    roleBadge.className = `badge badge-${state.user.role}`;
    
    // Show/hide admin panels
    const adminPanel = document.getElementById('admin-panel');
    if (state.user.role === 'admin') {
        adminPanel.classList.remove('hidden');
    } else {
        adminPanel.classList.add('hidden');
    }
    
    fetchElections();
}

async function fetchElections() {
    try {
        const elections = await apiRequest('/elections');
        state.elections = elections;
        renderElectionsList();
    } catch (err) {
        console.error("Could not fetch elections list", err);
    }
}

function renderElectionsList() {
    const listContainer = document.getElementById('elections-list');
    listContainer.innerHTML = '';
    
    if (state.elections.length === 0) {
        listContainer.innerHTML = `
            <div class="empty-state">
                <span class="material-icons-round">hourglass_empty</span>
                <p>No active elections found. Deploy some in the admin panel.</p>
            </div>
        `;
        return;
    }
    
    state.elections.forEach(election => {
        const card = document.createElement('div');
        card.className = 'election-card';
        
        const isCompleted = election.status === 'completed';
        const statusClass = isCompleted ? 'status-completed' : 'status-active';
        
        card.innerHTML = `
            <div class="election-info">
                <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                    <span class="status-badge ${statusClass}">${election.status}</span>
                </div>
                <h3>${election.title}</h3>
                <p>${election.description || 'No description provided.'}</p>
                <div style="font-size: 0.8rem; color: var(--text-muted);">
                    Candidates: ${election.candidates.join(', ')}
                </div>
            </div>
            <div class="election-actions">
                ${!isCompleted && state.user.role === 'voter' ? `
                    <button class="btn btn-primary btn-block vote-btn" data-id="${election.election_id}">
                        <span class="material-icons-round">how_to_vote</span>
                        <span>Cast Ballot</span>
                    </button>
                ` : ''}
                <button class="btn btn-icon btn-block results-btn" data-id="${election.election_id}" style="border-radius: var(--radius-md); justify-content: center;">
                    <span class="material-icons-round">analytics</span>
                    <span>View Live Standings</span>
                </button>
            </div>
        `;
        listContainer.appendChild(card);
    });
    
    // Bind actions
    document.querySelectorAll('.vote-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const electionId = e.currentTarget.getAttribute('data-id');
            openVoteModal(electionId);
        });
    });
    
    document.querySelectorAll('.results-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const electionId = e.currentTarget.getAttribute('data-id');
            openResultsModal(electionId);
        });
    });
}

// ==========================================
// CASTING BALLOT
// ==========================================
function openVoteModal(electionId) {
    const election = state.elections.find(el => el.election_id === electionId);
    if (!election) return;
    
    document.getElementById('vote-election-title').textContent = election.title;
    document.getElementById('vote-election-id').value = electionId;
    
    const optionsContainer = document.getElementById('vote-candidates-options');
    optionsContainer.innerHTML = '';
    
    election.candidates.forEach(cand => {
        const option = document.createElement('label');
        option.className = 'candidate-vote-option';
        option.innerHTML = `
            <input type="radio" name="selected-candidate" value="${cand}" required>
            <span>${cand}</span>
        `;
        optionsContainer.appendChild(option);
    });
    
    document.getElementById('vote-modal').classList.remove('hidden');
}

// ==========================================
// RESULTS MODAL & STANDINGS
// ==========================================
async function openResultsModal(electionId) {
    const election = state.elections.find(el => el.election_id === electionId);
    if (!election) return;
    
    document.getElementById('modal-election-title').textContent = election.title;
    document.getElementById('modal-election-description').textContent = election.description || 'No description provided.';
    
    const container = document.getElementById('results-bars-container');
    container.innerHTML = '<div style="text-align: center; padding: 20px;"><span class="material-icons-round" style="animation: spin 1s infinite linear;">sync</span> Loading...</div>';
    
    document.getElementById('results-modal').classList.remove('hidden');
    
    try {
        const data = await apiRequest(`/results?election_id=${electionId}`);
        const results = data.results || [];
        
        // Calculate total votes
        const totalVotes = results.reduce((sum, item) => sum + item.votes, 0);
        
        container.innerHTML = '';
        if (results.length === 0) {
            container.innerHTML = `<p style="text-align: center; color: var(--text-muted);">No candidates defined or votes recorded.</p>`;
            return;
        }
        
        results.forEach(res => {
            const pct = totalVotes > 0 ? ((res.votes / totalVotes) * 100).toFixed(1) : 0;
            const barRow = document.createElement('div');
            barRow.className = 'result-bar-row';
            barRow.innerHTML = `
                <div class="result-bar-info">
                    <span>${res.candidate}</span>
                    <span>${res.votes} votes (${pct}%)</span>
                </div>
                <div class="result-progress-bg">
                    <div class="result-progress-fill" style="width: 0%"></div>
                </div>
            `;
            container.appendChild(barRow);
            
            // Trigger animation on next frame
            setTimeout(() => {
                barRow.querySelector('.result-progress-fill').style.width = `${pct}%`;
            }, 100);
        });
    } catch (err) {
        container.innerHTML = `<p style="text-align: center; color: var(--color-danger);">Failed to retrieve standings.</p>`;
    }
}

// ==========================================================================
// INITIALIZATION & EVENT LISTENERS
// ==========================================================================
document.addEventListener('DOMContentLoaded', () => {
    // Check initial session
    if (state.token && state.user) {
        switchView('dashboard');
    } else {
        switchView('auth');
    }
    
    // Auth toggles
    document.getElementById('show-register-btn').addEventListener('click', (e) => {
        e.preventDefault();
        document.getElementById('login-form-container').classList.add('hidden');
        document.getElementById('register-form-container').classList.remove('hidden');
    });
    
    document.getElementById('show-login-btn').addEventListener('click', (e) => {
        e.preventDefault();
        document.getElementById('register-form-container').classList.add('hidden');
        document.getElementById('login-form-container').classList.remove('hidden');
    });
    
    // Register Form Handler
    document.getElementById('register-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = document.getElementById('register-username').value.trim();
        const password = document.getElementById('register-password').value;
        const role = document.querySelector('input[name="register-role"]:checked').value;
        
        try {
            await apiRequest('/auth/register', {
                method: 'POST',
                body: JSON.stringify({ username, password, role })
            });
            showToast("Registration successful! Please login.", "success");
            // Switch to login
            document.getElementById('register-form-container').classList.add('hidden');
            document.getElementById('login-form-container').classList.remove('hidden');
            document.getElementById('login-username').value = username;
        } catch (err) {
            // Error toast handled by apiRequest
        }
    });
    
    // Login Form Handler
    document.getElementById('login-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = document.getElementById('login-username').value.trim();
        const password = document.getElementById('login-password').value;
        
        try {
            const data = await apiRequest('/auth/login', {
                method: 'POST',
                body: JSON.stringify({ username, password })
            });
            login(data.token, data.user);
        } catch (err) {
            // Error toast handled by apiRequest
        }
    });
    
    // Logout Button
    document.getElementById('logout-btn').addEventListener('click', logout);
    
    // Refresh Button
    document.getElementById('refresh-btn').addEventListener('click', () => {
        fetchElections();
        showToast("Elections feed refreshed.", "info");
    });
    
    // Close Modal Buttons
    document.getElementById('close-modal-btn').addEventListener('click', () => {
        document.getElementById('results-modal').classList.add('hidden');
    });
    
    document.getElementById('close-vote-modal-btn').addEventListener('click', () => {
        document.getElementById('vote-modal').classList.add('hidden');
    });
    
    // Admin Candidate List Management
    document.getElementById('add-candidate-btn').addEventListener('click', () => {
        const list = document.getElementById('candidates-inputs-list');
        const count = list.querySelectorAll('.candidate-input-row').length + 1;
        
        const row = document.createElement('div');
        row.className = 'candidate-input-row';
        row.innerHTML = `
            <span class="material-icons-round">person</span>
            <input type="text" class="candidate-name-input" placeholder="Candidate Name ${count}" required>
            <button type="button" class="btn btn-icon btn-small remove-cand-btn" style="border-radius: 4px; padding: 2px;">
                <span class="material-icons-round" style="font-size: 16px;">delete</span>
            </button>
        `;
        list.appendChild(row);
        
        row.querySelector('.remove-cand-btn').addEventListener('click', () => {
            row.remove();
        });
    });
    
    // Create Election Submit Handler
    document.getElementById('create-election-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const title = document.getElementById('election-title').value.trim();
        const description = document.getElementById('election-description').value.trim();
        
        const candInputs = document.querySelectorAll('.candidate-name-input');
        const candidates = Array.from(candInputs)
            .map(input => input.value.trim())
            .filter(val => val !== '');
            
        if (candidates.length < 2) {
            showToast("An election requires at least 2 candidates.", "danger");
            return;
        }
        
        try {
            await apiRequest('/elections', {
                method: 'POST',
                body: JSON.stringify({ title, description, candidates })
            });
            showToast("Election successfully deployed to cloud!", "success");
            // Reset form
            document.getElementById('create-election-form').reset();
            const list = document.getElementById('candidates-inputs-list');
            list.innerHTML = `
                <div class="candidate-input-row">
                    <span class="material-icons-round">person</span>
                    <input type="text" class="candidate-name-input" placeholder="Candidate Name 1" required>
                </div>
                <div class="candidate-input-row">
                    <span class="material-icons-round">person</span>
                    <input type="text" class="candidate-name-input" placeholder="Candidate Name 2" required>
                </div>
            `;
            fetchElections();
        } catch (err) {
            // Error toast handled by apiRequest
        }
    });
    
    // Cast Vote Submit Handler
    document.getElementById('cast-vote-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const electionId = document.getElementById('vote-election-id').value;
        const selected = document.querySelector('input[name="selected-candidate"]:checked');
        
        if (!selected) {
            showToast("Please select a candidate to cast your vote.", "danger");
            return;
        }
        
        const candidate = selected.value;
        
        try {
            await apiRequest('/votes', {
                method: 'POST',
                body: JSON.stringify({ election_id: electionId, candidate })
            });
            showToast("Ballot recorded securely. Thank you for voting!", "success");
            document.getElementById('vote-modal').classList.add('hidden');
            fetchElections(); // Refresh feed
        } catch (err) {
            // Error toast handled by apiRequest
        }
    });
});
