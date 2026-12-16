
import { useEffect, useState } from 'react'
import { LayoutDashboard, PlusCircle, ClipboardCheck, History } from 'lucide-react'

function App() {
  const [active, setActive] = useState('Overview')
  const [search, setSearch] = useState('')
  const [workflows, setWorkflows] = useState([])
  const [workflowTotal, setWorkflowTotal] = useState(0)
  const [workflowLoading, setWorkflowLoading] = useState(false)
  const [workflowError, setWorkflowError] = useState('')
  const [requestText, setRequestText] = useState('')
  const [orderId, setOrderId] = useState('')
  const [createLoading, setCreateLoading] = useState(false)
  const [createError, setCreateError] = useState('')
  const [createSuccess, setCreateSuccess] = useState('')
  const [workflowRefresh, setWorkflowRefresh] = useState(0)
  const [approvalAction, setApprovalAction] = useState('')
  const [approvalError, setApprovalError] = useState('')
  const [approvalSuccess, setApprovalSuccess] = useState('')
  const [historyWorkflows, setHistoryWorkflows] = useState([])
  const [historyTotal, setHistoryTotal] = useState(0)
  const [historyPage, setHistoryPage] = useState(0)
  const [historyStatus, setHistoryStatus] = useState('all')
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')
  const [selectedWorkflow, setSelectedWorkflow] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const historyPageSize = 10

  const filteredHistory = historyWorkflows.filter((item) =>
    `${item.id} ${item.orderId || ''} ${item.request} ${item.status}`
      .toLowerCase()
      .includes(search.toLowerCase())
  )


  const filtered = workflows.filter((item) =>
    `${item.id} ${item.orderId || ''} ${item.request} ${item.status}`
      .toLowerCase()
      .includes(search.toLowerCase())
  )

  const pendingWorkflows = workflows.filter((item) => item.status === 'Awaiting approval')
  const completedCount = workflows.filter((item) => item.status === 'Completed').length
  const rejectedCount = workflows.filter((item) => item.status === 'Rejected').length

  const stats = [
    { label: 'Total workflows', value: workflowTotal, change: 'All recorded workflows', icon: '#', color: 'blue' },
    { label: 'Completed', value: completedCount, change: 'Loaded records', icon: '?', color: 'green' },
    { label: 'Pending approvals', value: pendingWorkflows.length, change: 'Awaiting review', icon: '?', color: 'amber' },
    { label: 'Rejected', value: rejectedCount, change: 'Loaded records', icon: '?', color: 'red' },
  ]

  const [authenticated, setAuthenticated] = useState(false)
  const [authLoading, setAuthLoading] = useState(true)
  const [loginToken, setLoginToken] = useState('')
  const [csrfToken, setCsrfToken] = useState('')
  const [loginError, setLoginError] = useState('')

  useEffect(() => {
    fetch('/dashboard-auth/me', { credentials: 'include' })
      .then((response) => {
        if (response.ok) {
          const csrfCookie = document.cookie.split('; ').find((item) => item.startsWith('waypoint_csrf='))
          setCsrfToken(csrfCookie ? decodeURIComponent(csrfCookie.split('=').slice(1).join('=')) : '')
          setAuthenticated(true)
        }
      })
      .catch(() => {})
      .finally(() => setAuthLoading(false))
  }, [])

  useEffect(() => {
    if (!authenticated) return

    let cancelled = false

    async function loadWorkflows() {
      setWorkflowLoading(true)
      setWorkflowError('')

      try {
        const response = await fetch('/dashboard-api/workflows?limit=100&offset=0', {
          credentials: 'include',
        })

        if (!response.ok) {
          throw new Error('Unable to load workflows. Please refresh the page.')
        }

        const data = await response.json()
        const statusLabels = {
          awaiting_approval: 'Awaiting approval',
          completed: 'Completed',
          rejected: 'Rejected',
          blocked: 'Blocked',
        }

        if (!cancelled) {
          setWorkflowTotal(data.total)
          setWorkflows(data.items.map((item) => ({
            id: item.thread_id,
            orderId: item.order_id,
            request: item.request,
            status: statusLabels[item.status] || item.status,
            date: item.created_at ? new Date(item.created_at).toLocaleString() : '?',
          })))
        }
      } catch (error) {
        if (!cancelled) {
          setWorkflowError(error.message || 'Unable to load workflows.')
        }
      } finally {
        if (!cancelled) setWorkflowLoading(false)
      }
    }

    loadWorkflows()

    return () => {
      cancelled = true
    }
  }, [authenticated, workflowRefresh])


  useEffect(() => {
    if (!authenticated || active !== 'Workflow history') return

    let cancelled = false

    async function loadHistory() {
      setHistoryLoading(true)
      setHistoryError('')

      try {
        const params = new URLSearchParams({
          limit: String(historyPageSize),
          offset: String(historyPage * historyPageSize),
        })

        if (historyStatus !== 'all') {
          params.set('status', historyStatus)
        }

        const response = await fetch(`/dashboard-api/workflows?${params}`, {
          credentials: 'include',
        })

        if (!response.ok) {
          throw new Error('Unable to load workflow history.')
        }

        const data = await response.json()
        const statusLabels = {
          awaiting_approval: 'Awaiting approval',
          completed: 'Completed',
          rejected: 'Rejected',
          blocked: 'Blocked',
        }

        if (!cancelled) {
          setHistoryTotal(data.total)
          setHistoryWorkflows(data.items.map((item) => ({
            id: item.thread_id,
            orderId: item.order_id,
            request: item.request,
            status: statusLabels[item.status] || item.status,
            date: item.created_at ? new Date(item.created_at).toLocaleString() : '?',
          })))
        }
      } catch (error) {
        if (!cancelled) {
          setHistoryError(error.message || 'Unable to load workflow history.')
        }
      } finally {
        if (!cancelled) setHistoryLoading(false)
      }
    }

    loadHistory()

    return () => {
      cancelled = true
    }
  }, [authenticated, active, historyPage, historyStatus, workflowRefresh])
  async function handleSelectWorkflow(threadId) {
    setActive('Workflow history')
    setSelectedWorkflow(null)
    setDetailError('')
    setDetailLoading(true)

    try {
      const response = await fetch(
        `/dashboard-api/workflows/${encodeURIComponent(threadId)}`,
        { credentials: 'include' }
      )
      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Unable to load workflow details.')
      }

      setSelectedWorkflow(data)
    } catch (error) {
      setDetailError(error.message || 'Unable to load workflow details.')
    } finally {
      setDetailLoading(false)
    }
  }
  async function handleCreateWorkflow(event) {
    event.preventDefault()
    setCreateError('')
    setCreateSuccess('')
    setCreateLoading(true)

    try {
      const response = await fetch('/dashboard-api/workflows', {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': csrfToken,
        },
        body: JSON.stringify({
          request: requestText,
          order_id: orderId.trim() || null,
        }),
      })

      const data = await response.json()
      if (!response.ok) {
        const detail = typeof data.detail === 'string'
          ? data.detail
          : data.detail?.result || 'Unable to create workflow.'
        throw new Error(detail)
      }

      setCreateSuccess(`Workflow created successfully. ID: ${data.thread_id}`)
      setRequestText('')
      setOrderId('')
      setWorkflowRefresh((value) => value + 1)
    } catch (error) {
      setCreateError(error.message || 'Unable to create workflow.')
    } finally {
      setCreateLoading(false)
    }
  }

  async function handleApproval(threadId, approved) {
    setApprovalError('')
    setApprovalSuccess('')
    setApprovalAction(threadId)

    try {
      const response = await fetch(
        `/dashboard-api/workflows/${encodeURIComponent(threadId)}/approval`,
        {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': csrfToken,
          },
          body: JSON.stringify({ approved }),
        }
      )

      const data = await response.json()
      if (!response.ok) {
        const detail = typeof data.detail === 'string'
          ? data.detail
          : 'Unable to process this approval.'
        throw new Error(detail)
      }

      setApprovalSuccess(
        approved ? 'Workflow approved successfully.' : 'Workflow rejected successfully.'
      )
      setWorkflowRefresh((value) => value + 1)
    } catch (error) {
      setApprovalError(error.message || 'Unable to process this approval.')
    } finally {
      setApprovalAction('')
    }
  }

  async function handleLogout() {
    try {
      const response = await fetch('/dashboard-auth/logout', {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Logout failed. Please try again.')
      setAuthenticated(false)
      setCsrfToken('')
      setActive('Overview')
    } catch (error) {
      setLoginError(error.message || 'Unable to log out.')
    }
  }
  async function handleLogin(event) {
    event.preventDefault()
    setLoginError('')
    try {
      const response = await fetch('/dashboard-auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ token: loginToken }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Login failed.')
      setCsrfToken(data.csrf_token)
      setAuthenticated(true)
      setLoginToken('')
    } catch (error) {
      setLoginError(error.message || 'Unable to connect to the server.')
    }
  }

  if (authLoading) {
    return <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">Checking administrator session...</div>
  }

  if (!authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4">
        <form onSubmit={handleLogin} className="w-full max-w-md rounded-2xl bg-white p-8 shadow-2xl">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-600 text-2xl font-bold text-white">W</div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">Waypoint</h1>
              <p className="text-sm text-slate-500">Administrator dashboard</p>
            </div>
          </div>
          <h2 className="text-lg font-semibold text-slate-900">Sign in</h2>
          <p className="mt-1 text-sm text-slate-500">Enter your administrator token to continue.</p>
          <label className="mt-6 block text-sm font-medium text-slate-700" htmlFor="admin-token">Administrator token</label>
          <input id="admin-token" type="password" autoComplete="current-password" required value={loginToken} onChange={(event) => setLoginToken(event.target.value)} className="mt-2 w-full rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100" placeholder="Enter administrator token" />
          {loginError && <p role="alert" className="mt-3 text-sm text-red-600">{loginError}</p>}
          <button type="submit" className="mt-5 w-full rounded-lg bg-blue-600 px-4 py-3 text-sm font-semibold text-white hover:bg-blue-700">Sign in securely</button>
        </form>
      </div>
    )
  }
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 md:flex">
      <aside className="flex w-full flex-col bg-slate-950 text-white md:min-h-screen md:w-64 md:shrink-0">
        <div className="flex items-center gap-3 border-b border-white/10 px-6 py-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-xl font-bold">W</div>
          <div>
            <h1 className="text-lg font-bold tracking-wide">Waypoint</h1>
            <p className="text-xs text-slate-400">Support operations</p>
          </div>
        </div>

        <div className="px-4 py-6">
          <p className="mb-3 px-3 text-xs font-semibold uppercase tracking-widest text-slate-500">Workspace</p>
          {['Overview', 'Create request', 'Approvals', 'Workflow history'].map((item) => (
            <button
              key={item}
              onClick={() => setActive(item)}
              className={`mb-1 flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm transition ${
                active === item ? 'bg-blue-600 font-semibold text-white' : 'text-slate-300 hover:bg-white/10'
              }`}
            >
              <span className="w-5 flex justify-center">{item === 'Overview' ? <LayoutDashboard size={18} /> : item === 'Create request' ? <PlusCircle size={18} /> : item === 'Approvals' ? <ClipboardCheck size={18} /> : <History size={18} />}</span>
              {item}
              {item === 'Approvals' && <span className="ml-auto rounded-full bg-amber-400 px-2 py-0.5 text-xs font-bold text-slate-950">{pendingWorkflows.length}</span>}
            </button>
          ))}
        </div>

        <div className="mt-auto border-t border-white/10 p-5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-700 text-sm font-semibold">A</div>
            <div>
              <p className="text-sm font-medium">Administrator</p>
              <p className="text-xs text-slate-400">Workspace admin</p>
            </div>
          </div>
          <button onClick={handleLogout} className="mt-5 w-full rounded-lg border border-white/15 px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-white/10 hover:text-white">Sign out</button>
        </div>
      </aside>

      <main className="min-w-0 flex-1">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-5 lg:px-10">
          <div>
            <p className="text-sm text-slate-500">Workspace / {active}</p>
            <h2 className="mt-1 text-2xl font-bold tracking-tight">{active}</h2>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-500 sm:inline">December 11, 2026</span>
            <button className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700" onClick={() => setActive('Create request')}>
              + New request
            </button>
          </div>
        </header>

        <div className="space-y-8 p-6 lg:p-10">
          {active === 'Create request' ? (
            <section className="mx-auto max-w-3xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-6">
                <h3 className="text-lg font-bold">Create support workflow</h3>
                <p className="mt-1 text-sm text-slate-500">Describe the customer's issue. Waypoint will classify and process the request.</p>
              </div>
              <form onSubmit={handleCreateWorkflow} className="space-y-5">
                <div>
                  <label htmlFor="workflow-request" className="mb-2 block text-sm font-medium text-slate-700">Customer request</label>
                  <textarea id="workflow-request" required minLength={1} maxLength={12000} rows={6} value={requestText} onChange={(event) => setRequestText(event.target.value)} placeholder="Example: I received a damaged product and would like help with a refund." className="w-full rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100" />
                  <p className="mt-1 text-right text-xs text-slate-400">{requestText.length}/12000</p>
                </div>
                <div>
                  <label htmlFor="workflow-order" className="mb-2 block text-sm font-medium text-slate-700">Order ID <span className="font-normal text-slate-400">(optional)</span></label>
                  <input id="workflow-order" maxLength={128} value={orderId} onChange={(event) => setOrderId(event.target.value)} placeholder="Example: A1001" className="w-full rounded-lg border border-slate-300 px-4 py-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100" />
                </div>
                {createError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{createError}</p>}
                {createSuccess && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{createSuccess}</p>}
                <div className="flex flex-wrap gap-3">
                  <button type="submit" disabled={createLoading || !requestText.trim()} className="rounded-lg bg-blue-600 px-5 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">{createLoading ? 'Creating workflow...' : 'Create workflow'}</button>
                  <button type="button" onClick={() => { setRequestText(''); setOrderId(''); setCreateError(''); setCreateSuccess('') }} className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50">Clear</button>
                </div>
              </form>
            </section>
          ) : active === 'Overview' ? (
          <>
          <section>
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h3 className="text-lg font-bold">Operations overview</h3>
                <p className="mt-1 text-sm text-slate-500">Monitor your support workflows and refund operations.</p>
              </div>
              <span className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600">Last 30 days</span>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {stats.map((stat) => (
                <div key={stat.label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium text-slate-500">{stat.label}</p>
                    <span className={`flex h-9 w-9 items-center justify-center rounded-lg text-lg font-bold ${
                      stat.color === 'blue' ? 'bg-blue-50 text-blue-600' :
                      stat.color === 'green' ? 'bg-emerald-50 text-emerald-600' :
                      stat.color === 'amber' ? 'bg-amber-50 text-amber-600' : 'bg-red-50 text-red-600'
                    }`}>{stat.icon}</span>
                  </div>
                  <p className="mt-4 text-3xl font-bold tracking-tight">{stat.value}</p>
                  <p className="mt-2 text-xs text-slate-500">{stat.change}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="grid gap-6 xl:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm xl:col-span-2">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-bold">Recent workflows</h3>
                  <p className="mt-1 text-sm text-slate-500">Latest customer support activity</p>
                </div>
                <button onClick={() => setActive('Workflow history')} className="text-sm font-semibold text-blue-600 hover:text-blue-700">View all -&gt;</button>
              </div>

              <div className="mb-4">
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search workflows..."
                  className="w-full rounded-lg border border-slate-200 px-4 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[650px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                      <th className="pb-3 font-semibold">Workflow</th>
                      <th className="pb-3 font-semibold">Order</th>
                      <th className="pb-3 font-semibold">Status</th>
                      <th className="pb-3 font-semibold">Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((item) => (
                      <tr key={item.id} className="border-b border-slate-50 last:border-0">
                        <td className="py-4">
                          <button type="button" onClick={() => handleSelectWorkflow(item.id)} className="text-left font-semibold text-blue-600 hover:text-blue-800 hover:underline">{item.id}</button>
                          <p className="mt-1 max-w-52 truncate text-xs text-slate-500">{item.request}</p>
                        </td>
                        <td className="py-4 text-slate-600">{item.orderId || '?'}</td>
                        <td className="py-4">
                          <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${
                            item.status === 'Completed' ? 'bg-emerald-50 text-emerald-700' :
                            item.status === 'Awaiting approval' ? 'bg-amber-50 text-amber-700' :
                            'bg-red-50 text-red-700'
                          }`}>{item.status}</span>
                        </td>
                        <td className="py-4 whitespace-nowrap text-xs text-slate-500">{item.date}</td>
                      </tr>
                    ))}
                    {!workflowLoading && !workflowError && filtered.length === 0 && (
                      <tr>
                        <td colSpan="4" className="py-8 text-center text-sm text-slate-500">
                          No matching workflows found.
                        </td>
                      </tr>
                    )}
                    {workflowLoading && (
                      <tr><td colSpan="4" className="py-8 text-center text-sm text-slate-500">Loading workflows...</td></tr>
                    )}
                    {workflowError && (
                      <tr><td colSpan="4" className="py-8 text-center text-sm text-red-600">{workflowError}</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-5">
                <h3 className="font-bold">Pending approvals</h3>
                <p className="mt-1 text-sm text-slate-500">Requests requiring your attention</p>
              </div>
              <div className="rounded-xl bg-amber-50 p-4">
                <p className="text-3xl font-bold text-amber-700">{pendingWorkflows.length}</p>
                <p className="mt-1 text-sm text-amber-800">Awaiting administrator review</p>
              </div>
              <div className="mt-5 space-y-4">
                {pendingWorkflows.length === 0 ? (
                  <p className="py-4 text-sm text-slate-500">No pending approvals.</p>
                ) : (
                  pendingWorkflows.map((item) => (
                    <div key={item.id} className="border-b border-slate-100 pb-4">
                      <p className="text-sm font-semibold">{item.request}</p>
                      <p className="mt-1 text-xs text-slate-500">Order {item.orderId || '?'}</p>
                      <p className="mt-2 text-xs text-amber-700">{item.status}</p>
                    </div>
                  ))
                )}
              </div>
              <button onClick={() => setActive('Approvals')} className="mt-2 w-full rounded-lg border border-slate-200 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50">
                Review approvals
              </button>
            </div>
          </section>

          <footer className="flex flex-wrap justify-between gap-2 border-t border-slate-200 pt-5 text-xs text-slate-400">
            <span>Waypoint Support Operations</span>
            <span>Live workflow data | Connected to workflow API</span>
          </footer>
          </>
          ) : active === 'Approvals' ? (
            <section className="space-y-6">
              <div>
                <h3 className="text-lg font-bold">Pending approvals</h3>
                <p className="mt-1 text-sm text-slate-500">
                  Review customer requests and approve or reject the proposed workflow.
                </p>
              </div>

              {approvalSuccess && (
                <div role="status" className="rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-800">
                  {approvalSuccess}
                </div>
              )}

              {approvalError && (
                <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {approvalError}
                </div>
              )}

              {workflowLoading ? (
                <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
                  Loading pending approvals...
                </div>
              ) : workflowError ? (
                <div role="alert" className="rounded-xl border border-red-200 bg-white p-6 text-sm text-red-700">
                  {workflowError}
                </div>
              ) : pendingWorkflows.length === 0 ? (
                <div className="rounded-xl border border-slate-200 bg-white p-10 text-center shadow-sm">
                  <h4 className="font-semibold text-slate-800">No pending approvals</h4>
                  <p className="mt-2 text-sm text-slate-500">
                    New workflows requiring administrator review will appear here.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {pendingWorkflows.map((item) => (
                    <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
                            Awaiting approval
                          </span>
                          <h4 className="mt-3 font-semibold text-slate-900">
                            Customer request
                          </h4>
                        </div>
                        <span className="text-xs text-slate-500">{item.date}</span>
                      </div>

                      <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-slate-700">
                        {item.request}
                      </p>

                      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-500">
                        <span>Order ID: <strong className="text-slate-700">{item.orderId || 'Not provided'}</strong></span>
                        <span>Workflow ID: <strong className="font-mono text-xs text-slate-700">{item.id}</strong></span>
                      </div>

                      <div className="mt-6 flex flex-wrap gap-3 border-t border-slate-100 pt-5">
                        <button
                          type="button"
                          disabled={approvalAction !== ''}
                          onClick={() => handleApproval(item.id, true)}
                          className="rounded-lg bg-green-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-green-700 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {approvalAction === item.id ? 'Processing...' : 'Approve'}
                        </button>
                        <button
                          type="button"
                          disabled={approvalAction !== ''}
                          onClick={() => handleApproval(item.id, false)}
                          className="rounded-lg border border-red-300 px-5 py-2.5 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Reject
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          ) : active === 'Workflow history' ? (
            <section className="space-y-6">
              <div>
                <h3 className="text-lg font-bold">Workflow history</h3>
                <p className="mt-1 text-sm text-slate-500">
                  Search and review previously recorded customer support workflows.
                </p>
              </div>
              {(detailLoading || detailError || selectedWorkflow) && (
                <div className="rounded-xl border border-blue-200 bg-white p-6 shadow-sm">
                  <div className="flex items-center justify-between gap-4">
                    <h4 className="font-semibold text-slate-900">Workflow details</h4>
                    {selectedWorkflow && (
                      <button type="button" onClick={() => setSelectedWorkflow(null)} className="text-sm font-medium text-slate-500 hover:text-slate-800">
                        Close
                      </button>
                    )}
                  </div>
                  {detailLoading && <p className="mt-4 text-sm text-slate-500">Loading workflow details...</p>}
                  {detailError && <p role="alert" className="mt-4 text-sm text-red-600">{detailError}</p>}
                  {selectedWorkflow && (
                    <div className="mt-4 space-y-4 text-sm">
                      <div>
                        <p className="text-xs font-semibold uppercase text-slate-500">Customer request</p>
                        <p className="mt-1 text-slate-800">{selectedWorkflow.request || 'Not provided'}</p>
                      </div>
                      <div className="grid gap-4 sm:grid-cols-2">
                        <div>
                          <p className="text-xs font-semibold uppercase text-slate-500">Order ID</p>
                          <p className="mt-1 text-slate-800">{selectedWorkflow.order_id || 'Not provided'}</p>
                        </div>
                        <div>
                          <p className="text-xs font-semibold uppercase text-slate-500">Status</p>
                          <p className="mt-1 text-slate-800">{selectedWorkflow.status || 'Unknown'}</p>
                        </div>
                        <div>
                          <p className="text-xs font-semibold uppercase text-slate-500">Created</p>
                          <p className="mt-1 text-slate-800">{selectedWorkflow.created_at ? new Date(selectedWorkflow.created_at).toLocaleString() : 'Not available'}</p>
                        </div>
                        <div>
                          <p className="text-xs font-semibold uppercase text-slate-500">Last updated</p>
                          <p className="mt-1 text-slate-800">{selectedWorkflow.updated_at ? new Date(selectedWorkflow.updated_at).toLocaleString() : 'Not available'}</p>
                        </div>
                      </div>
                      <div>
                        <p className="text-xs font-semibold uppercase text-slate-500">Workflow ID</p>
                        <p className="mt-1 break-all font-mono text-xs text-slate-700">{selectedWorkflow.thread_id}</p>
                      </div>
                      <div>
                        <p className="text-xs font-semibold uppercase text-slate-500">Result</p>
                        <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 text-xs text-slate-700">{selectedWorkflow.result == null ? 'No result recorded.' : typeof selectedWorkflow.result === 'string' ? selectedWorkflow.result : JSON.stringify(selectedWorkflow.result, null, 2)}</pre>
                      </div>
                    </div>
                  )}
                </div>
              )}
              <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
                  <div>
                    <h4 className="font-semibold text-slate-900">All workflows</h4>
                    <p className="mt-1 text-xs text-slate-500">
                      Showing {historyTotal === 0 ? 0 : historyPage * historyPageSize + 1}
                      {' '}to{' '}
                      {Math.min((historyPage + 1) * historyPageSize, historyTotal)}
                      {' '}of {historyTotal} workflows
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-3">
                    <div>
                      <label htmlFor="history-status" className="mb-1 block text-xs font-medium text-slate-600">
                        Filter by status
                      </label>
                      <select
                        id="history-status"
                        value={historyStatus}
                        onChange={(event) => {
                          setHistoryStatus(event.target.value)
                          setHistoryPage(0)
                        }}
                        className="rounded-lg border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                      >
                        <option value="all">All statuses</option>
                        <option value="awaiting_approval">Awaiting approval</option>
                        <option value="completed">Completed</option>
                        <option value="rejected">Rejected</option>
                        <option value="blocked">Blocked</option>
                      </select>
                    </div>

                    <div>
                      <label htmlFor="history-search" className="mb-1 block text-xs font-medium text-slate-600">
                        Search this page
                      </label>
                      <input
                        id="history-search"
                        value={search}
                        onChange={(event) => setSearch(event.target.value)}
                        placeholder="Search ID, order or request..."
                        className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                      />
                    </div>
                  </div>
                </div>

                {historyLoading ? (
                  <p className="py-10 text-center text-sm text-slate-500">Loading workflow history...</p>
                ) : historyError ? (
                  <p role="alert" className="py-10 text-center text-sm text-red-600">{historyError}</p>
                ) : filteredHistory.length === 0 ? (
                  <p className="py-10 text-center text-sm text-slate-500">
                    {historyWorkflows.length === 0
                      ? 'No workflows found for this status.'
                      : 'No matching workflows on this page.'}
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[700px] text-left text-sm">
                      <thead>
                        <tr className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                          <th className="pb-3 font-semibold">Workflow</th>
                          <th className="pb-3 font-semibold">Order ID</th>
                          <th className="pb-3 font-semibold">Status</th>
                          <th className="pb-3 font-semibold">Created</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredHistory.map((item) => (
                          <tr key={item.id} className="border-b border-slate-50 last:border-0">
                            <td className="py-4">
                              <button type="button" onClick={() => handleSelectWorkflow(item.id)} className="text-left font-semibold text-blue-600 hover:text-blue-800 hover:underline">{item.id}</button>
                              <p className="mt-1 max-w-md text-xs text-slate-500">{item.request}</p>
                            </td>
                            <td className="py-4 text-slate-600">{item.orderId || '?'}</td>
                            <td className="py-4">
                              <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${
                                item.status === 'Completed' ? 'bg-emerald-50 text-emerald-700' :
                                item.status === 'Awaiting approval' ? 'bg-amber-50 text-amber-700' :
                                item.status === 'Rejected' ? 'bg-red-50 text-red-700' :
                                'bg-slate-100 text-slate-700'
                              }`}>{item.status}</span>
                            </td>
                            <td className="whitespace-nowrap py-4 text-xs text-slate-500">{item.date}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                  <p className="text-xs text-slate-500">
                    Page {historyPage + 1} of {Math.max(1, Math.ceil(historyTotal / historyPageSize))}
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={historyPage === 0 || historyLoading}
                      onClick={() => setHistoryPage((page) => Math.max(0, page - 1))}
                      className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={(historyPage + 1) * historyPageSize >= historyTotal || historyLoading}
                      onClick={() => setHistoryPage((page) => page + 1)}
                      className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </div>
            </section>
          ) : (
            <section className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
              <h3 className="text-lg font-bold">{active}</h3>
              <p className="mt-2 text-sm text-slate-500">This workspace section is not implemented yet.</p>
            </section>
          )}
        </div>
      </main>
    </div>
  )
}

export default App
