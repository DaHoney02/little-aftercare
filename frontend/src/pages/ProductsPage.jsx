import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { createPortal } from 'react-dom'
import { chatApi } from '../api.js'

import {
  getProductList,
  createProduct,
  getProductDetail,
  updateProduct,
  deleteProduct,
  extractProductFromImage,
  generateProductAftercareAdvice,
} from '../api/product.js'

import '../styles/products.css'

// 商品表单初始值。
// 新增商品时使用；编辑时会用已有商品数据覆盖。
const EMPTY_FORM = {
  name: '',
  brand: '',
  model: '',
  category: '',
  purchase_price: '',
  purchase_date: '',
  purchase_channel: '',
  description: '',
}


const AI_FIELD_LABELS = {
  name: '商品名称',
  brand: '品牌',
  model: '型号',
  category: '商品分类',
  purchase_price: '购买价格',
  purchase_date: '购买日期',
  purchase_channel: '购买渠道',
  description: '商品描述',
}


const PAGE_SIZE = 10

// 形变展开时长，需与 products.css 中的 .5s 保持一致
const MORPH_DURATION = 500

function createChatSessionId() {
  const key = 'little-aftercare-product-advice-session'
  const existing = sessionStorage.getItem(key)
  if (existing) return existing
  const sessionId = globalThis.crypto?.randomUUID?.() || `product-${Date.now()}-${Math.random().toString(36).slice(2)}`
  sessionStorage.setItem(key, sessionId)
  return sessionId
}

// 将后端返回的日期显示为本地日期。
function formatDate(value, includeTime = false) {
  if (!value) {
    return '未填写'
  }

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }

  const options = includeTime
    ? {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      }
    : {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }

  return new Intl.DateTimeFormat('zh-CN', options).format(date)
}

function formatFileSize(bytes) {
  if (bytes === null || bytes === undefined) {
    return '未知大小'
  }

  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }

  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// 金额显示。
function formatPrice(value) {
  if (value === null || value === undefined || value === '') {
    return '未填写'
  }

  return `¥${Number(value).toFixed(2)}`
}

// 商品分类显示。
function getCategoryLabel(category) {
  if (!category) {
    return '未分类'
  }
  return category
}

// 售后记录状态
function getAftercareStatusLabel(status) {
  const labels = {
    pending: '待处理',
    processing: '处理中',
    completed: '已完成',
    cancelled: '已取消',
  }

  return labels[status] || status || '未知状态'
}

// 任务状态
function getTaskStatusLabel(status) {
  const labels = {
    pending: '待开始',
    in_progress: '进行中',
    completed: '已完成',
    cancelled: '已取消',
  }
  return labels[status] || status || '未知状态'
}
// 任务优先级
function getTaskPriorityLabel(priority) {
  const labels = {
    low: '低',
    medium: '普通',
    high: '高',
    urgent: '紧急',
  }
  return labels[priority] || priority || '普通'
}

/**
 * 全窗口形变弹层。
 *
 * 与任务中心保持一致的做法：
 * 1. 通过 Portal 挂到 document.body，彻底摆脱父级 transform / overflow 造成的
 *    包含块囚禁，弹层永远以浏览器视口为参照；
 * 2. 首次渲染时按触发按钮的尺寸与位置落位，两帧后切换 is-expanded，
 *    由 CSS 过渡把这一小块区域形变为全屏遮罩；
 * 3. 内容层尺寸恒定，靠容器裁切逐步露出，收敛过程中不会拉伸变形。
 */
function MorphShell({
  anchorRect,
  expanded,
  onBackdropClose,
  className = '',
  children,
}) {
  const viewportRef = useRef(null)
  const [entered, setEntered] = useState(false)

  // 落位：必须在浏览器绘制前写入，否则会先闪一下全屏再缩回原位
  useLayoutEffect(() => {
    const element = viewportRef.current
    if (!element || !anchorRect) return

    element.style.left = `${anchorRect.left}px`
    element.style.top = `${anchorRect.top}px`
    element.style.width = `${anchorRect.width}px`
    element.style.height = `${anchorRect.height}px`
    element.style.borderRadius = `${Math.max(8, anchorRect.height / 2)}px`
  }, [anchorRect])

  // 双击 rAF：让初始位置先完成一次样式计算，再触发形变过渡
  useEffect(() => {
    if (!expanded) {
      setEntered(false)
      return undefined
    }

    let secondFrame
    const firstFrame = requestAnimationFrame(() => {
      secondFrame = requestAnimationFrame(() => setEntered(true))
    })

    return () => {
      cancelAnimationFrame(firstFrame)
      if (secondFrame) cancelAnimationFrame(secondFrame)
    }
  }, [expanded])

  // 形变期间锁住背景滚动
  useEffect(() => {
    if (!expanded) return undefined

    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previousOverflow
    }
  }, [expanded])

  // Esc 关闭
  useEffect(() => {
    if (!expanded) return undefined

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') onBackdropClose?.()
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [expanded, onBackdropClose])

  return createPortal(
    <div
      ref={viewportRef}
      className={`products-morph-viewport ${entered ? 'is-expanded' : ''} ${className}`}
      onMouseDown={(event) => {
        // 用 mousedown 而非 click：避免在输入框里拖选文本、松手落到浮层上时误关闭
        if (!event.target.closest?.('.products-modal, .products-confirm-modal')) {
          onBackdropClose?.()
        }
      }}
    >
      <div className="products-morph-viewport-content">{children}</div>
    </div>,
    document.body,
  )
}

export default function ProductsPage() {
  // -----------------------------
  // 1. 商品列表数据
  // -----------------------------
  const [products, setProducts] = useState([])
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(0)
  const [loading, setLoading] = useState(false)

  // -----------------------------
  // 2. 搜索、筛选、排序、分页
  // -----------------------------
  const [searchInput, setSearchInput] = useState('')
  const [keyword, setKeyword] = useState('')
  const [category, setCategory] = useState('')
  const [sortBy, setSortBy] = useState('created_at')
  const [sortOrder, setSortOrder] = useState('desc')
  const [page, setPage] = useState(1)

  // -----------------------------
  // 3. 表单和弹窗状态
  // -----------------------------
  const [modalType, setModalType] = useState('')
  const [form, setForm] = useState(EMPTY_FORM)
  const [editingProductId, setEditingProductId] = useState(null)
  const [detailProduct, setDetailProduct] = useState(null)
  const [adviceSessionId] = useState(createChatSessionId)
  const [aftercareAdvice, setAftercareAdvice] = useState(null)
  const [adviceBusy, setAdviceBusy] = useState(false)
  const [adviceError, setAdviceError] = useState('')
  const [adviceResult, setAdviceResult] = useState('')

  // 删除
  const [deletingProduct, setDeletingProduct] = useState(null)
  const [deleting, setDeleting] = useState(false)

  // -----------------------------
  // 4. 形变弹层状态
  // -----------------------------
  // 每个弹窗各自记录触发按钮的矩形，用于把形变起点对准按钮
  const [modalAnchorRect, setModalAnchorRect] = useState(null)
  const [modalExpanded, setModalExpanded] = useState(false)
  const [detailAnchorRect, setDetailAnchorRect] = useState(null)
  const [detailExpanded, setDetailExpanded] = useState(false)
  const [deleteAnchorRect, setDeleteAnchorRect] = useState(null)
  const [deleteExpanded, setDeleteExpanded] = useState(false)

  // 关闭时先收缩再卸载，退场时表单内容仍然可见，不会突然清空
  const modalCloseTimer = useRef(null)
  const detailCloseTimer = useRef(null)
  const deleteCloseTimer = useRef(null)

  // -----------------------------
  // 5. 页面提示
  // -----------------------------
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 弹窗级错误：保存错误显示在表单弹窗内部，删除错误显示在删除确认弹窗内部，
  // 避免被全屏遮罩挡住。
  const [modalError, setModalError] = useState('')
  const [deleteError, setDeleteError] = useState('')

  // AI 图片识别状态
  const imageInputRef = useRef(null)
  const [extracting, setExtracting] = useState(false)

  // 标记当前表单是否由 AI 图片识别填充。
  const [imageExtracted, setImageExtracted] = useState(false)

  // 保存 AI 无法识别的字段，提醒用户手动补充。
  const [extractMissingFields, setExtractMissingFields] = useState([])

  useEffect(
    () => () => {
      clearTimeout(modalCloseTimer.current)
      clearTimeout(detailCloseTimer.current)
      clearTimeout(deleteCloseTimer.current)
    },
    [],
  )

  /**
   * 获取商品列表。
   *
   * 这里把请求参数统一放在一个对象中，
   * 方便后续增加更多筛选条件。
   */
  const loadProducts = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const result = await getProductList({
        page,
        page_size: PAGE_SIZE,
        keyword,
        category,
        sort_by: sortBy,
        sort_order: sortOrder,
      })

      // 对照 ProductPageResponse：
      // items、total、page、page_size、total_pages。
      setProducts(Array.isArray(result.items) ? result.items : [])
      setTotal(result.total || 0)
      setTotalPages(result.total_pages || 0)
    } catch (err) {
      setError(err.message || '商品列表加载失败')
    } finally {
      setLoading(false)
    }
  }, [page, keyword, category, sortBy, sortOrder])

  /**
   * 页面首次进入，以及查询条件变化时重新请求。
   */
  useEffect(() => {
    loadProducts()
  }, [loadProducts])

  /**
   * 搜索输入防抖。
   *
   * 用户停止输入 300ms 后再真正请求，
   * 避免每输入一个字符就请求一次后端。
   */
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setKeyword(searchInput.trim())
      setPage(1)
    }, 300)

    return () => {
      window.clearTimeout(timer)
    }
  }, [searchInput])

  /**
   * 更新表单字段。
   *
   * 用户一旦修改内容就清掉上一次的保存错误，
   * 否则旧的「请填写商品名称」会一直挂在表单顶部。
   */
  function handleFormChange(event) {
    const { name, value } = event.target

    setForm((currentForm) => ({
      ...currentForm,
      [name]: value,
    }))

    setModalError('')
  }


  /**
   * AI 商品图片识别。
   *
   * 流程：
   * 选择图片 -> 上传后端 -> 接收候选数据
   * -> 填充新增表单 -> 用户确认 -> 手动保存。
   */
  async function handleProductImageSelect(event) {
    const file = event.target.files?.[0]

    // 清空选择器，允许重复选择同一张图片。
    event.target.value = ''

    if (!file) return

    // 前端先校验，减少无效上传。
    const allowedTypes = [
      'image/jpeg',
      'image/png',
      'image/webp',
    ]

    if (!allowedTypes.includes(file.type)) {
      setError('请选择 JPG、PNG 或 WEBP 图片')
      return
    }

    if (file.size > 10 * 1024 * 1024) {
      setError('图片不能超过 10MB')
      return
    }

    clearTimeout(modalCloseTimer.current)

    setExtracting(true)
    setError('')
    setNotice('')
    setModalError('')
    setExtractMissingFields([])
    setImageExtracted(false)

    try {
      // 调用后端 /products/extract-image。
      const response = await extractProductFromImage(file)
      const data = response?.data

      if (!data || typeof data !== 'object') {
        throw new Error('识别结果格式异常，请重新上传')
      }

      // 将 AI 结果转换为现有表单格式。
      setForm({
        ...EMPTY_FORM,
        name: data.name || '',
        brand: data.brand || '',
        model: data.model || '',
        category: data.category || '',
        purchase_price:
          data.purchase_price == null
            ? ''
            : String(data.purchase_price),
        purchase_date: data.purchase_date || '',
        purchase_channel: data.purchase_channel || '',
        description: data.description || '',
      })

      // 保存缺失字段，供用户检查和补充。
      const missingFields = Array.isArray(data.missing_fields)
        ? data.missing_fields
        : []

      setExtractMissingFields(missingFields)
      setImageExtracted(true)

      // 识别结果只进入新增模式，不覆盖已有商品。
      setEditingProductId(null)
      setModalType('create')
      setModalExpanded(true)

      setNotice('图片识别完成，请核对并补充商品信息')

    } catch (err) {
      setError(err.message || '商品图片识别失败')
    } finally {
      setExtracting(false)
    }
  }


  /**
   * 打开新增商品弹窗。
   */
  function openCreateModal(event) {
    const rect = event?.currentTarget?.getBoundingClientRect?.()

    clearTimeout(modalCloseTimer.current)
    setModalError('')
    if (rect) setModalAnchorRect(rect)

    setForm({ ...EMPTY_FORM })
    setImageExtracted(false)
    setExtractMissingFields([])
    setEditingProductId(null)
    setModalType('create')
    setModalExpanded(true)
    setError('')

  }

  /**
   * 打开编辑商品弹窗。
   *
   * 先请求详情，避免只依赖列表中可能不完整的数据。
   * 锚点矩形在请求前先取好，等数据回来再展开。
   */
  async function openEditModal(productId, anchorEl) {
    const rect = anchorEl?.getBoundingClientRect?.()
    if (rect) setModalAnchorRect(rect)

    // 清掉上一次关闭动画遗留的定时器，
    // 否则它会在新弹窗展开后把表单数据清空。
    clearTimeout(modalCloseTimer.current)

    setModalError('')
    setError('')

    try {
      const product = await getProductDetail(productId)

      setForm({
        name: product.name || '',
        brand: product.brand || '',
        model: product.model || '',
        category: product.category || '',
        purchase_price:
          product.purchase_price === null ? '' : String(product.purchase_price),
        purchase_date: product.purchase_date || '',
        purchase_channel: product.purchase_channel || '',
        description: product.description || '',
      })

      setEditingProductId(productId)
      setModalType('edit')
      setModalExpanded(true)
      setImageExtracted(false)
      setExtractMissingFields([])
    } catch (err) {
      setError(err.message || '商品详情获取失败')
    }
  }

  /**
   * 打开商品详情。
   */
  async function openDetail(productId, anchorEl) {
    const rect = anchorEl?.getBoundingClientRect?.()
    if (rect) setDetailAnchorRect(rect)
    setError('')

    try {
      const product = await getProductDetail(productId)
      setAftercareAdvice(null)
      setAdviceError('')
      setAdviceResult('')
      setDetailProduct(product)
      setDetailExpanded(true)
    } catch (err) {
      setError(err.message || '商品详情获取失败')
    }
  }

  async function generateAftercareAdvice() {
    if (!detailProduct || adviceBusy) return
    setAdviceBusy(true)
    setAdviceError('')
    setAdviceResult('')
    try {
      const plan = await generateProductAftercareAdvice(
        detailProduct.id,
        adviceSessionId,
        '请结合商品档案和相关售后记录，分析风险并给出可执行的下一步建议。',
      )
      setAftercareAdvice(plan)
    } catch (error) {
      setAdviceError(error.message || '暂时无法生成售后建议')
    } finally {
      setAdviceBusy(false)
    }
  }

  async function confirmAftercareAdvice(confirm) {
    if (adviceBusy) return
    setAdviceBusy(true)
    setAdviceError('')
    try {
      const result = await chatApi.send(
        [{ role: 'user', content: confirm ? '确认' : '取消' }],
        adviceSessionId,
      )
      setAdviceResult(result?.answer || (confirm ? '售后建议已确认。' : '已取消，本次没有创建任务。'))
      setAftercareAdvice(null)
    } catch (error) {
      setAdviceError(error.message || '提交确认失败')
    } finally {
      setAdviceBusy(false)
    }
  }

  /**
   * 关闭表单弹窗。
   *
   * 先让形变收回，500ms 后再清理数据：
   * 收缩过程中表单内容仍在，不会出现「弹窗还在、字段已空」的跳变。
   *
   * force 为 true 时允许在保存过程中强制关闭，
   * 只在保存成功后由 handleSubmit 传入。
   */
  function closeModal(force = false) {
    // 保存过程中禁止通过遮罩、Esc 或关闭按钮退出。
    if (submitting && !force) return

    setModalExpanded(false)
    clearTimeout(modalCloseTimer.current)

    modalCloseTimer.current = window.setTimeout(() => {
      setModalType('')
      setEditingProductId(null)
      setForm({ ...EMPTY_FORM })
      setModalAnchorRect(null)
      setImageExtracted(false)
      setExtractMissingFields([])
      setModalError('')
    }, MORPH_DURATION)
  }

  function closeDetail() {
    setDetailExpanded(false)
    clearTimeout(detailCloseTimer.current)
    detailCloseTimer.current = window.setTimeout(() => {
      setDetailProduct(null)
      setDetailAnchorRect(null)
    }, MORPH_DURATION)
  }

  function closeDelete() {
    if (deleting) return

    setDeleteExpanded(false)
    clearTimeout(deleteCloseTimer.current)
    deleteCloseTimer.current = window.setTimeout(() => {
      setDeletingProduct(null)
      setDeleteAnchorRect(null)
      setDeleteError('')
    }, MORPH_DURATION)
  }

  /**
   * 提交新增或编辑表单。
   */
  async function handleSubmit(event) {
    event.preventDefault()

    // 防止网络较慢时重复点击产生多次请求。
    if (submitting) return

    if (!form.name.trim()) {
      setModalError('请填写商品名称')
      return
    }

    const price =
      form.purchase_price.trim() === ''
        ? null
        : Number(form.purchase_price)

    if (
      price !== null &&
      (!Number.isFinite(price) || price < 0)
    ) {
      setModalError('购买价格必须是大于或等于 0 的有效数字')
      return
    }

    setSubmitting(true)
    setModalError('')

    // 整理提交数据。
    // 空字符串转为 null，避免把空字符串写入可选字段。
    const payload = {
      name: form.name.trim(),
      brand: form.brand.trim() || null,
      model: form.model.trim() || null,
      category: form.category.trim() || null,
      purchase_price: price,
      purchase_date: form.purchase_date || null,
      purchase_channel: form.purchase_channel.trim() || null,
      description: form.description.trim() || null,
    }

    try {
      if (modalType === 'create') {
        await createProduct(payload)
        setNotice('商品档案创建成功')
      } else if (modalType === 'edit') {
        await updateProduct(editingProductId, payload)
        setNotice('商品档案更新成功')
      }

      // 保存成功，强制关闭（绕过 submitting 守卫）。
      closeModal(true)

      // 保存完成后重新加载列表。
      await loadProducts()
    } catch (err) {
      // 保存错误显示在弹窗内部，不再用页面级 setError。
      setModalError(err.message || '商品保存失败，请重试')
    } finally {
      setSubmitting(false)
    }
  }

  /**
   * 删除商品。
   */
  function openDeleteModel(product, anchorEl) {
    const rect = anchorEl?.getBoundingClientRect?.()
    clearTimeout(deleteCloseTimer.current)
    if (rect) setDeleteAnchorRect(rect)

    setDeletingProduct(product)
    setDeleteError('')
    setDeleteExpanded(true)
  }

  async function handleDelete() {
    if (!deletingProduct || deleting) return

    setDeleting(true)
    setDeleteError('')

    try {
      await deleteProduct(deletingProduct.id)
      setNotice('该商品档案已删除')
      closeDelete()

      // 如果当前页删除后变空，回到上一页。
      if (products.length === 1 && page > 1) {
        setPage((currentPage) => currentPage - 1)
      } else {
        await loadProducts()
      }
    } catch (err) {
      setDeleteError(err.message || '商品删除失败，请重试')
    } finally {
      setDeleting(false)
    }
  }

  /**
   * 重置搜索条件。
   */
  function resetFilters() {
    setSearchInput('')
    setKeyword('')
    setCategory('')
    setSortBy('created_at')
    setSortOrder('desc')
    setPage(1)
  }

  return (
    <section className="products-page">
      {/* 页面标题 */}
      <div className="products-heading">
          <div>
            <div className="eyebrow">PRODUCT ARCHIVE</div>
            <h2>商品档案</h2>
            <p>集中管理购买过的商品信息，为售后事项留存依据。</p>
          </div>

          <div className="products-heading-actions">

            {/* 隐藏的图片选择器 */}
            <input
              ref={imageInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              hidden
              onChange={handleProductImageSelect}
            />

            {/* AI 图片识别 */}
            <button
              type="button"
              className="secondary-button"
              disabled={extracting}
              onClick={(event) => {
                const rect = event.currentTarget.getBoundingClientRect()

                setModalAnchorRect(rect)
                imageInputRef.current?.click()
              }}
            >
              {extracting ? 'AI 识别中...' : 'AI 图片识别'}
            </button>

            {/* 原有手动新增 */}
            <button
              type="button"
              className="primary-button"
              onClick={openCreateModal}
            >
              ＋ 新增商品
            </button>

          </div>
      </div>

      {/* 页面提示 */}
      {error && (
        <div className="products-alert error">
          {error}
          <button type="button" onClick={() => setError('')}>
            ×
          </button>
        </div>
      )}

      {notice && (
        <div className="products-alert success">
          {notice}
          <button type="button" onClick={() => setNotice('')}>
            ×
          </button>
        </div>
      )}

      {/* 搜索和筛选 */}
      <div className="products-query-panel">
        <label className="products-search">
          <span>⌕</span>
          <input
            type="search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="搜索商品名称、品牌、型号..."
          />
          {searchInput && (
            <button type="button" onClick={() => setSearchInput('')}>
              ×
            </button>
          )}
        </label>

        <label className="products-control">
          <span>商品分类</span>
          <input
            type="text"
            value={category}
            onChange={(event) => {
              setCategory(event.target.value)
              setPage(1)
            }}
            placeholder="输入分类名称"
          />
        </label>


        <label className="products-control">
          <span>排序方式</span>

          <select
            value={`${sortBy}:${sortOrder}`}
            onChange={(event) => {
              const [nextSortBy, nextSortOrder] =
                event.target.value.split(':')

              setSortBy(nextSortBy)
              setSortOrder(nextSortOrder)
              setPage(1)
            }}
          >
            <option value="updated_at:desc">最近更新</option>
            <option value="updated_at:asc">最早更新</option>

            <option value="purchase_date:desc">购买日期从近到远</option>
            <option value="purchase_date:asc">购买日期从远到近</option>

            <option value="purchase_price:desc">价格从高到低</option>
            <option value="purchase_price:asc">价格从低到高</option>
          </select>
        </label>


        <button type="button" className="secondary-button" onClick={resetFilters}>
          重置条件
        </button>
      </div>

      {/* 商品列表 */}
      <div className="products-list">
        {loading ? (
          <div className="products-empty">
            <div className="loader" />
            <p>正在加载商品档案...</p>
          </div>
        ) : products.length === 0 ? (
          <div className="products-empty">
            <div className="products-empty-icon">▤</div>
            <strong>{total > 0 ? '没有找到符合条件的商品' : '还没有商品档案'}</strong>
            <p>
              {total > 0
                ? '可以调整关键词或筛选条件后重试。'
                : '添加商品信息，开始建立你的商品档案。'}
            </p>
            {total === 0 && (
              <button
                type="button"
                className="primary-button compact"
                onClick={openCreateModal}
              >
                ＋ 添加第一件商品
              </button>
            )}
          </div>
        ) : (
          products.map((product) => (
            <article className="product-card" key={product.id}>
              <div className="product-card-icon">{product.name?.slice(0, 1) || '物'}</div>

              <div className="product-card-main">
                <div className="product-card-title">
                  <h3>{product.name}</h3>
                  <span className="product-category">{getCategoryLabel(product.category)}</span>
                </div>

                <p className="product-card-subtitle">
                  {product.brand || '未填写品牌'}
                  {product.model ? ` · ${product.model}` : ''}
                </p>

                <div className="product-card-meta">
                  <span>购买价格：{formatPrice(product.purchase_price)}</span>
                  <span>购买日期：{formatDate(product.purchase_date)}</span>
                </div>


              </div>

              <div className="product-card-actions">
                <button
                  type="button"
                  className="text-button"
                  onClick={(event) => openDetail(product.id, event.currentTarget)}
                >
                  详情
                </button>
                <button
                  type="button"
                  className="text-button"
                  onClick={(event) => openEditModal(product.id, event.currentTarget)}
                >
                  编辑
                </button>
                <button
                  type="button"
                  className="text-button danger"
                  onClick={(event) => openDeleteModel(product, event.currentTarget)}
                >
                  删除
                </button>
              </div>
            </article>
          ))
        )}
      </div>

      {/* 分页 */}
      {!loading && totalPages > 0 && (
        <div className="products-pagination">
          <span>
            共 {total} 件商品，第 {page} / {totalPages} 页
          </span>

          <div>
            <button
              type="button"
              className="secondary-button"
              disabled={page <= 1}
              onClick={() => setPage((currentPage) => currentPage - 1)}
            >
              上一页
            </button>
            <button
              type="button"
              className="secondary-button"
              disabled={page >= totalPages}
              onClick={() => setPage((currentPage) => currentPage + 1)}
            >
              下一页
            </button>
          </div>
        </div>
      )}

      {/* 删除确认弹窗 */}
      {deletingProduct && (
        <MorphShell
          anchorRect={deleteAnchorRect}
          expanded={deleteExpanded}
          className="products-morph--delete"
          onBackdropClose={closeDelete}
        >
          <div className="products-confirm-modal" role="dialog" aria-modal="true" aria-labelledby="product-delete-title" tabIndex={-1}>
            <div className="products-confirm-icon">!</div>
            <h3 id="product-delete-title">确认删除商品？</h3>
            <p>
              确定删除「{deletingProduct.name}」吗？
              删除后将无法恢复，请谨慎操作。
            </p>

            {/* 删除失败提示：放在弹窗内部，不会被遮罩挡住 */}
            {deleteError && (
              <div className="products-alert error" role="alert">
                {deleteError}
              </div>
            )}

            <div className="products-modal-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={deleting}
                onClick={closeDelete}
              >
                取消
              </button>
              <button
                type="button"
                className="danger-button"
                disabled={deleting}
                onClick={handleDelete}
              >
                {deleting ? '删除中...' : '确认删除'}
              </button>
            </div>
          </div>
        </MorphShell>
      )}

      {/* 新增 / 编辑弹窗 */}
      {modalType && (
        <MorphShell
          anchorRect={modalAnchorRect}
          expanded={modalExpanded}
          onBackdropClose={closeModal}
        >
          <div className="products-modal" role="dialog" aria-modal="true" aria-labelledby="product-modal-title" tabIndex={-1}>
            <div className="products-modal-heading" id="product-modal-title">
              <div>
                <div className="eyebrow">PRODUCT INFORMATION</div>
                <h3>{modalType === 'create' ? '新增商品' : '编辑商品'}</h3>
              </div>

              <button
                type="button"
                className="icon-button"
                onClick={closeModal}
                disabled={submitting}
              >
                ×
              </button>
            </div>

            <form onSubmit={handleSubmit} className="products-modal-form">
              <div className="products-modal-body">
                {/* 保存错误提示：放在表单最前面 */}
                {modalError && (
                  <div className="products-alert error" role="alert">
                    {modalError}
                  </div>
                )}

                {imageExtracted && (
                  <div className="products-ai-result-hint">
                    <div className="products-ai-result-title">
                      <span>AI</span>
                      <strong>图片识别结果已填入</strong>
                    </div>

                    <p>识别内容仅供参考，请核对后再保存商品档案。</p>

                    {extractMissingFields.length > 0 && (
                      <div className="products-ai-missing">
                        <strong>需要手动补充：</strong>
                        {extractMissingFields
                          .map((field) => AI_FIELD_LABELS[field] || field)
                          .join('、')}
                      </div>
                    )}
                  </div>
                )}
                <div className="products-form-grid">
                  <label>
                    <span>商品名称 *</span>
                    <input
                      name="name"
                      value={form.name}
                      onChange={handleFormChange}
                      maxLength={200}
                      required
                      placeholder="例如：无线蓝牙耳机"
                    />
                  </label>

                  <label>
                    <span>品牌</span>
                    <input
                      name="brand"
                      value={form.brand}
                      onChange={handleFormChange}
                      maxLength={100}
                      placeholder="例如：Sony"
                    />
                  </label>

                  <label>
                    <span>型号</span>
                    <input
                      name="model"
                      value={form.model}
                      onChange={handleFormChange}
                      maxLength={100}
                      placeholder="商品型号"
                    />
                  </label>

                  <label>
                    <span>分类</span>
                    <input
                      name="category"
                      value={form.category}
                      onChange={handleFormChange}
                      maxLength={100}
                      placeholder="例如：数码产品"
                    />
                  </label>

                  <label>
                    <span>购买价格</span>
                    <input
                      name="purchase_price"
                      type="number"
                      min="0"
                      step="0.01"
                      value={form.purchase_price}
                      onChange={handleFormChange}
                      placeholder="请输入购买价格"
                    />
                  </label>

                  <label>
                    <span>购买日期</span>
                    <input
                      name="purchase_date"
                      type="date"
                      value={form.purchase_date}
                      onChange={handleFormChange}
                    />
                  </label>

                  <label>
                    <span>购买渠道</span>
                    <input
                      name="purchase_channel"
                      value={form.purchase_channel}
                      onChange={handleFormChange}
                      maxLength={100}
                      placeholder="例如：淘宝、京东、线下门店"
                    />
                  </label>

                  <label className="products-form-full">
                    <span>商品描述 / 备注</span>
                    <textarea
                      name="description"
                      value={form.description}
                      onChange={handleFormChange}
                      rows={4}
                      placeholder="可以填写商品特点、购买说明等信息"
                    />
                  </label>
                </div>
              </div>

              <div className="products-modal-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={closeModal}
                  disabled={submitting}
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="primary-button compact"
                  disabled={submitting}
                >
                  {submitting ? '保存中...' : '保存商品'}
                </button>
              </div>
            </form>
          </div>
        </MorphShell>
      )}

      {/* 商品详情弹窗 */}
      {detailProduct && (
        <MorphShell
          anchorRect={detailAnchorRect}
          expanded={detailExpanded}
          className="products-morph--detail"
          onBackdropClose={closeDetail}
        >
          <div className="products-modal products-detail-modal" role="dialog" aria-modal="true" aria-labelledby="product-detail-title" tabIndex={-1}>
            {/* 弹窗标题 */}
            <div className="products-modal-heading" id="product-detail-title">
              <div>
                <div className="eyebrow">PRODUCT DETAILS</div>
                <h3>{detailProduct.name}</h3>
              </div>

              <button
                type="button"
                className="icon-button"
                onClick={closeDetail}
              >
                ×
              </button>
            </div>

            <div className="products-modal-body">
              {/* 商品基础信息 */}
              <section className="products-detail-section">
                <div className="products-section-heading">
                  <h4>商品信息</h4>
                  <span>PRODUCT</span>
                </div>

                <div className="products-detail-grid">
                  <div>
                    <span>品牌</span>
                    <strong>{detailProduct.brand || '未填写'}</strong>
                  </div>

                  <div>
                    <span>型号</span>
                    <strong>{detailProduct.model || '未填写'}</strong>
                  </div>

                  <div>
                    <span>分类</span>
                    <strong>{detailProduct.category || '未分类'}</strong>
                  </div>

                  <div>
                    <span>购买价格</span>
                    <strong>{formatPrice(detailProduct.purchase_price)}</strong>
                  </div>

                  <div>
                    <span>购买日期</span>
                    <strong>{formatDate(detailProduct.purchase_date)}</strong>
                  </div>

                  <div>
                    <span>购买渠道</span>
                    <strong>{detailProduct.purchase_channel || '未填写'}</strong>
                  </div>

                  <div className="products-detail-full">
                    <span>商品描述</span>
                    <p>{detailProduct.description || '暂无描述'}</p>
                  </div>

                  <div>
                    <span>创建时间</span>
                    <strong>{formatDate(detailProduct.created_at, true)}</strong>
                  </div>

                  <div>
                    <span>更新时间</span>
                    <strong>{formatDate(detailProduct.updated_at, true)}</strong>
                  </div>
                </div>
              </section>

              {/* 商品详情内的 AI 售后建议 */}
              <section className="products-detail-section product-advice-section">
                <div className="products-section-heading">
                  <h4>AI 售后建议</h4>
                  <span>基于当前商品资料</span>
                </div>
                <p>结合已登记的售后记录、期限和任务生成建议，确认后才会创建任务。</p>
                {!aftercareAdvice && !adviceResult && (
                  <button type="button" className="primary-button" onClick={generateAftercareAdvice} disabled={adviceBusy}>
                    {adviceBusy ? '正在分析…' : '分析售后情况'}
                  </button>
                )}
                {aftercareAdvice && (
                  <div className="product-advice-result">
                    <strong>{aftercareAdvice.title}</strong>
                    <p>{aftercareAdvice.summary}</p>
                    {aftercareAdvice.evidence?.length > 0 && (
                      <ul>{aftercareAdvice.evidence.map((item, index) => <li key={index}>{item.detail}</li>)}</ul>
                    )}
                    {aftercareAdvice.steps?.map((step, index) => (
                      <article key={index}><strong>{index + 1}. {step.title}</strong><p>{step.description}</p></article>
                    ))}
                    {aftercareAdvice.steps?.length > 0 && (
                      <div className="product-advice-actions">
                        <button type="button" onClick={() => confirmAftercareAdvice(false)} disabled={adviceBusy}>取消</button>
                        <button type="button" className="primary-button" onClick={() => confirmAftercareAdvice(true)} disabled={adviceBusy}>确认并创建任务</button>
                      </div>
                    )}
                  </div>
                )}
                {adviceResult && <p role="status">{adviceResult}</p>}
                {adviceError && <p className="products-form-error" role="alert">{adviceError}</p>}
              </section>

              {/* 售后记录 */}
              <section className="products-detail-section">
                <div className="products-section-heading">
                  <h4>售后记录</h4>
                  <span>
                    {(detailProduct.aftercare_records || []).length} 条记录
                  </span>
                </div>

                {(detailProduct.aftercare_records || []).length === 0 ? (
                  <div className="products-related-empty">
                    暂无关联售后记录
                  </div>
                ) : (
                  <div className="products-related-list">
                    {detailProduct.aftercare_records.map((record) => (
                      <article
                        className="products-related-card"
                        key={record.id}
                      >
                        <div className="products-related-main">
                          <strong>{record.title}</strong>

                          <div className="products-related-meta">
                            <span>平台：{record.platform || '未填写'}</span>
                            <span>
                              购买日期：{formatDate(record.purchase_date)}
                            </span>
                            <span>
                              退货截止：{formatDate(record.return_deadline)}
                            </span>
                            <span>
                              保修截止：{formatDate(record.warranty_deadline)}
                            </span>
                          </div>

                          {record.notes && (
                            <p>{record.notes}</p>
                          )}
                        </div>

                        <span className="products-related-status">
                          {getAftercareStatusLabel(record.status)}
                        </span>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              {/* 购物凭证 */}
              <section className="products-detail-section">
                <div className="products-section-heading">
                  <h4>购物凭证</h4>
                  <span>
                    {(detailProduct.credentials || []).length} 份凭证
                  </span>
                </div>

                {(detailProduct.credentials || []).length === 0 ? (
                  <div className="products-related-empty">
                    暂无关联购物凭证
                  </div>
                ) : (
                  <div className="products-related-list">
                    {detailProduct.credentials.map((credential) => (
                      <article
                        className="products-related-card"
                        key={credential.id}
                      >
                        <div className="products-related-main">
                          <strong>{credential.file_name}</strong>

                          <div className="products-related-meta">
                            <span>
                              类型：{credential.content_type || '未知'}
                            </span>
                            <span>
                              大小：{formatFileSize(
                                credential.file_size
                              )}
                            </span>
                            <span>
                              上传时间：{formatDate(credential.created_at, true)}
                            </span>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              {/* 关联任务 */}
              <section className="products-detail-section">
                <div className="products-section-heading">
                  <h4>关联任务</h4>
                  <span>
                    {(detailProduct.tasks || []).length} 项任务
                  </span>
                </div>

                {(detailProduct.tasks || []).length === 0 ? (
                  <div className="products-related-empty">
                    暂无关联任务
                  </div>
                ) : (
                  <div className="products-related-list">
                    {detailProduct.tasks.map((task) => (
                      <article
                        className="products-related-card"
                        key={task.id}
                      >
                        <div className="products-related-main">
                          <strong>{task.title}</strong>

                          {task.description && (
                            <p>{task.description}</p>
                          )}

                          <div className="products-related-meta">
                            <span>
                              计划时间：{formatDate(task.scheduled_at, true)}
                            </span>
                            <span>
                              提醒时间：{formatDate(task.reminder_at, true)}
                            </span>
                            <span>
                              优先级：{getTaskPriorityLabel(task.priority)}
                            </span>
                          </div>
                        </div>

                        <span className="products-related-status">
                          {getTaskStatusLabel(task.status)}
                        </span>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </div>
          </div>
        </MorphShell>
      )}
    </section>
  )
}
