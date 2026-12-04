
import { useEffect, useMemo, useState } from 'react'
import { getProductList } from '../api/product.js'
import { carePlanApi } from '../api.js'
import '../styles/care-plan.css'

// 前端结构预览：不推测购买日期、退货期限或保修期限。
// 后端 Agent 接入后，再用真实生成结果替换这组本地预览数据。
function createPlanPreview(product) {
  return [
    {
      id: 'proof',
      title: '整理并核对购买凭证',
      description: '确认订单截图、发票或支付记录是否齐全。',
      source: '售后准备建议',
      dueDate: '',
      reminder: false,
      enabled: true,
      needsReview: false,
    },
    {
      id: 'policy',
      title: '核实退货与保修政策',
      description: '根据购买渠道和商品售后政策，确认具体期限。',
      source: '需要核实：当前没有可靠的期限依据',
      dueDate: '',
      reminder: true,
      enabled: true,
      needsReview: true,
    },
    {
      id: 'date',
      title: '补充购买日期和订单信息',
      description: product?.purchase_date
        ? `已读取购买日期：${product.purchase_date}，请核对是否准确。`
        : '当前商品档案没有购买日期，需要手动补充。',
      source: product?.purchase_date ? '商品档案' : '商品档案缺少资料',
      dueDate: '',
      reminder: false,
      enabled: true,
      needsReview: !product?.purchase_date,
    },
  ]
}

function CarePlanWorkspace({ onBack, onOpenTasks }) {
  const [products, setProducts] = useState([])
  const [selectedProductId, setSelectedProductId] = useState('')
  const [loadingProducts, setLoadingProducts] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [planItems, setPlanItems] = useState([])
  const [previewReady, setPreviewReady] = useState(false)
  const [executionOpen, setExecutionOpen] = useState(true)
  const [contextOpen, setContextOpen] = useState(true)
  const [message, setMessage] = useState('')
  const [planId, setPlanId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')

  // 商品列表复用已有接口，不额外增加后端请求。
  useEffect(() => {
    let cancelled = false

    async function loadProducts() {
      setLoadingProducts(true)
      setLoadError('')

      try {
        const result = await getProductList({
          page: 1,
          page_size: 100,
          sort_by: 'created_at',
          sort_order: 'desc',
        })

        if (cancelled) return

        const items = Array.isArray(result?.items) ? result.items : []
        setProducts(items)

        if (items.length > 0) {
          setSelectedProductId(String(items[0].id))
        }
      } catch (error) {
        if (!cancelled) {
          setLoadError(error?.message || '商品列表加载失败，请稍后重试。')
        }
      } finally {
        if (!cancelled) setLoadingProducts(false)
      }
    }

    loadProducts()

    return () => {
      cancelled = true
    }
  }, [])

  const selectedProduct = useMemo(
    () => products.find(
      (item) => String(item.id) === String(selectedProductId),
    ) || null,
    [products, selectedProductId],
  )

  const enabledCount = planItems.filter((item) => item.enabled).length
  const reminderCount = planItems.filter(
    (item) => item.enabled && item.reminder,
  ).length

  const handleGeneratePreview = async (prompt = message) => {
    if (!selectedProduct || busy) return
    setBusy(true); setActionError('')
    try {
      const plan = await carePlanApi.generate(selectedProduct.id, prompt || '请为该商品制定完整的售后计划')
      setPlanId(plan.plan_id ?? plan.id)
      setMessage('')
      setPlanItems((plan.steps || []).map((step, index) => ({
        id: String(index + 1), title: step.title, description: step.description,
        source: (plan.evidence || []).map((item) => item.detail).join('；') || '售后计划 Agent',
        dueDate: step.suggested_date || '', reminder: false, enabled: true,
        needsReview: !step.suggested_date,
      })))
      setPreviewReady(true)
    } catch (error) { setActionError(error.message || '计划生成失败') }
    finally { setBusy(false) }
  }

  const handleConfirm = async () => {
    if (!planId || busy) return
    setBusy(true); setActionError('')
    const items = planItems.map((item) => ({
      id: item.id, title: item.title, description: item.description, source: item.source,
      due_date: item.dueDate || null, due_date_status: item.dueDate ? 'confirmed' : 'needs_confirmation',
      reminder_enabled: item.reminder, included: item.enabled,
    }))
    try {
      await carePlanApi.update(planId, items)
      await carePlanApi.confirm(planId, items)
      setActionError('计划已确认，任务与提醒已创建。')
    } catch (error) { setActionError(error.message || '确认计划失败') }
    finally { setBusy(false) }
  }

  const updatePlanItem = (id, patch) => {
    setPlanItems((current) =>
      current.map((item) =>
        item.id === id ? { ...item, ...patch } : item,
      ),
    )
  }

  const handleProductChange = (event) => {
    setSelectedProductId(event.target.value)
    setPlanItems([])
    setPreviewReady(false)
  }

  return (
    <section className="care-workspace">
      <header className="care-page-heading">
        <div>
          <div className="care-eyebrow">CARE STUDIO · AI PLANNING</div>
          <h1>售后计划工作室</h1>
          <p>围绕商品和售后期限，整理下一步需要完成的事项。</p>
        </div>

        <div className="care-heading-actions">
          <span className="care-save-status">
            <i />
            前端预览
          </span>
          <button
            type="button"
            className="care-ghost-button"
            onClick={onBack}
          >
            返回工作台
          </button>
        </div>
      </header>

      <div className="care-workspace-grid">
        {/* 左侧：Agent 对话入口 */}
        <aside className="care-chat-panel">
          <div className="care-chat-header">
            <div className="care-orbit-mark">
              <span />
              <i />
            </div>
            <div>
              <strong>Care Planning Agent</strong>
              <small>售后计划助手</small>
            </div>
            <span className="care-agent-status">{busy ? '处理中' : '已连接'}</span>
          </div>

          <div className="care-chat-body">
            <div className="care-welcome">
              <span className="care-welcome-symbol">✳</span>
              <h2>让售后安排更有条理</h2>
              <p>
                选择一件商品，我会围绕购买信息、凭证和售后期限，
                帮你整理需要处理的事项。
              </p>
            </div>

            <div className="care-chat-note">
              <strong>开始规划前</strong>
              <p>先在右侧选择商品，再生成计划结构预览。</p>
            </div>

            <div className="care-prompt-list">
              <button
                type="button"
                onClick={handleGeneratePreview}
                disabled={!selectedProduct}
              >
                为这件商品整理售后事项
                <span>→</span>
              </button>
              <button
                type="button"
                onClick={() => setContextOpen((value) => !value)}
              >
                {contextOpen ? '收起' : '查看'}商品资料
                <span>→</span>
              </button>
            </div>
          </div>

          <div className="care-chat-composer">
              <textarea rows={2} value={message} onChange={(event) => setMessage(event.target.value)}
              disabled={busy} placeholder="描述你希望安排的售后事项..."
            />
            <button type="button" disabled={busy || !selectedProduct} onClick={() => handleGeneratePreview()}>
              {busy ? '处理中…' : '发送'}
            </button>
            {actionError && <small role="alert">{actionError}</small>}
          </div>
        </aside>

        {/* 右侧：计划画布 */}
        <main className="care-plan-canvas">
          <div className="care-canvas-heading">
            <div>
              <span className="care-section-kicker">YOUR CARE PLAN</span>
              <h2>售后计划</h2>
              <p>先核实资料，再确定期限和提醒。</p>
            </div>
            <span className="care-plan-state">
              {previewReady ? '待确认' : '尚未生成'}
            </span>
          </div>

          {/* 商品上下文 */}
          <section className="care-context-card">
            <div className="care-card-heading">
              <div>
                <span className="care-section-kicker">PRODUCT CONTEXT</span>
                <h3>商品资料</h3>
              </div>
              <button
                type="button"
                className="care-text-button"
                onClick={() => setContextOpen((value) => !value)}
              >
                {contextOpen ? '收起' : '展开'}
              </button>
            </div>

            {contextOpen && (
              <>
                <label className="care-product-select">
                  <span>选择商品</span>
                  <select
                    value={selectedProductId}
                    onChange={handleProductChange}
                    disabled={loadingProducts || products.length === 0}
                  >
                    <option value="">
                      {loadingProducts ? '正在加载商品...' : '请选择商品'}
                    </option>
                    {products.map((product) => (
                      <option key={product.id} value={product.id}>
                        {product.name}
                        {product.brand ? ` · ${product.brand}` : ''}
                      </option>
                    ))}
                  </select>
                </label>

                {loadError && (
                  <div className="care-inline-error" role="alert">
                    {loadError}
                  </div>
                )}

                {!loadingProducts && !loadError && products.length === 0 && (
                  <div className="care-empty-product">
                    <strong>还没有商品档案</strong>
                    <p>先在商品档案中添加商品，再回来制定售后计划。</p>
                  </div>
                )}

                {selectedProduct && (
                  <div className="care-product-summary">
                    <div className="care-product-icon">
                      {(selectedProduct.name || '物').slice(0, 1)}
                    </div>
                    <div className="care-product-info">
                      <strong>{selectedProduct.name}</strong>
                      <span>
                        {[selectedProduct.brand, selectedProduct.model]
                          .filter(Boolean)
                          .join(' · ') || '品牌 / 型号未填写'}
                      </span>
                    </div>
                    <span className="care-product-category">
                      {selectedProduct.category || '未分类'}
                    </span>
                  </div>
                )}

                {selectedProduct && (
                  <div className="care-context-facts">
                    <div>
                      <span>购买日期</span>
                      <strong>
                        {selectedProduct.purchase_date || '待补充'}
                      </strong>
                    </div>
                    <div>
                      <span>购买渠道</span>
                      <strong>
                        {selectedProduct.purchase_channel || '待补充'}
                      </strong>
                    </div>
                    <div>
                      <span>购买价格</span>
                      <strong>
                        {selectedProduct.purchase_price != null
                          ? `¥${selectedProduct.purchase_price}`
                          : '未填写'}
                      </strong>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>

          {/* Agent 执行摘要 */}
          <section className="care-execution-card">
            <button
              type="button"
              className="care-execution-toggle"
              onClick={() => setExecutionOpen((value) => !value)}
              aria-expanded={executionOpen}
            >
              <span>
                <span className="care-section-kicker">AGENT ACTIVITY</span>
                <strong>规划过程</strong>
              </span>
              <span>{executionOpen ? '收起 −' : '展开 +'}</span>
            </button>

            {executionOpen && (
              <div className="care-execution-steps">
                <div className="care-step done">
                  <i>1</i>
                  <div>
                    <strong>读取商品资料</strong>
                    <small>从商品档案获取已有信息</small>
                  </div>
                  <span>已就绪</span>
                </div>
                <div className="care-step">
                  <i>2</i>
                  <div>
                    <strong>核对售后依据</strong>
                    <small>检查购买日期、凭证和期限信息</small>
                  </div>
                  <span>待接入</span>
                </div>
                <div className="care-step">
                  <i>3</i>
                  <div>
                    <strong>生成售后计划</strong>
                    <small>整理事项、日期和提醒建议</small>
                  </div>
                  <span>待接入</span>
                </div>
              </div>
            )}
          </section>

          {/* 计划事项 */}
          <section className="care-items-section">
            <div className="care-card-heading">
              <div>
                <span className="care-section-kicker">PLAN TIMELINE</span>
                <h3>计划事项</h3>
              </div>
              <button
                type="button"
                className="care-generate-button"
                onClick={handleGeneratePreview}
                disabled={!selectedProduct}
              >
                {busy ? '正在生成…' : '生成售后计划'}
              </button>
            </div>

            {!previewReady ? (
              <div className="care-plan-empty">
                <div className="care-empty-orbit">✳</div>
                <strong>等待生成售后计划</strong>
                <p>选择商品后，向 Agent 描述需求并生成计划。</p>
              </div>
            ) : (
              <div className="care-plan-list">
                {planItems.map((item, index) => (
                  <article
                    className={`care-plan-item ${item.enabled ? '' : 'disabled'}`}
                    key={item.id}
                  >
                    <div className="care-item-index">{String(index + 1).padStart(2, '0')}</div>

                    <div className="care-item-content">
                      <div className="care-item-title-row">
                        <input
                          aria-label="事项标题"
                          value={item.title}
                          onChange={(event) =>
                            updatePlanItem(item.id, { title: event.target.value })
                          }
                        />
                        <label className="care-item-enabled">
                          <input
                            type="checkbox"
                            checked={item.enabled}
                            onChange={(event) =>
                              updatePlanItem(item.id, { enabled: event.target.checked })
                            }
                          />
                          纳入计划
                        </label>
                      </div>

                      <p>{item.description}</p>

                      <div className="care-item-source">
                        <span>依据</span>
                        {item.source}
                      </div>

                      {item.needsReview && (
                        <div className="care-review-hint">
                          <span>!</span>
                          资料待核实，不应直接推算截止日期
                        </div>
                      )}

                      <div className="care-item-controls">
                        <label>
                          <span>计划日期</span>
                          <input
                            type="date"
                            value={item.dueDate}
                            onChange={(event) =>
                              updatePlanItem(item.id, { dueDate: event.target.value })
                            }
                          />
                        </label>
                        <label className="care-reminder-toggle">
                          <input
                            type="checkbox"
                            checked={item.reminder}
                            onChange={(event) =>
                              updatePlanItem(item.id, { reminder: event.target.checked })
                            }
                          />
                          创建提醒
                        </label>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          {/* 固定在画布底部的确认栏 */}
          <footer className="care-plan-footer">
            <div className="care-plan-counts">
              <strong>{enabledCount} 项任务</strong>
              <span>{reminderCount} 条提醒</span>
            </div>
            <div className="care-plan-footer-actions">
              <button
                type="button"
                className="care-ghost-button"
                onClick={() => {
                  setPlanItems([])
                  setPreviewReady(false)
                }}
                disabled={!previewReady}
              >
                清空预览
              </button>
              <button
                type="button"
                className="care-confirm-button"
                disabled={!planId || busy}
                onClick={handleConfirm}
              >
                {busy ? '正在提交…' : '确认计划并创建任务'}
              </button>
            </div>
          </footer>
        </main>
      </div>
    </section>
  )
}

export default CarePlanWorkspace
