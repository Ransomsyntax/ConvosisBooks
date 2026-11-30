const PDF_TEMPLATE_MODULES = [
  { key: 'quotes', label: 'Quotes' },
  { key: 'sales-orders', label: 'Sales Orders' },
  { key: 'invoices', label: 'Invoices' },
  { key: 'recurring-invoices', label: 'Recurring Invoices' },
  { key: 'purchase-orders', label: 'Purchase Orders' },
  { key: 'bills', label: 'Bills' }
];

const PDF_TEMPLATE_SECTIONS = [
  ['company', 'Company Header'],
  ['document', 'Document Details'],
  ['party', 'Customer / Vendor'],
  ['items', 'Items Table'],
  ['totals', 'Totals'],
  ['custom_fields', 'Custom Fields'],
  ['notes', 'Notes'],
  ['terms', 'Terms & Conditions'],
  ['signature', 'Signature']
];

const PDF_TEMPLATE_COLUMNS = [
  ['description', 'Description'],
  ['hsn_sac', 'HSN/SAC'],
  ['quantity', 'Quantity'],
  ['unit', 'Unit'],
  ['rate', 'Rate'],
  ['discount', 'Discount'],
  ['tax', 'Tax'],
  ['total', 'Amount']
];

const PDF_TEMPLATE_DEFAULT_CONFIG = {
  page_size: 'A4',
  custom_page_size: { width: 210, height: 297 },
  orientation: 'portrait',
  margins: { top: 14, right: 14, bottom: 16, left: 14 },
  font_family: 'Helvetica',
  font_size: 9,
  heading_size: 13,
  table_padding: 5,
  section_spacing_mm: 8,
  primary_color: '#1a56db',
  body_color: '#1e293b',
  heading_color: '#1a56db',
  page_background: '#ffffff',
  page_border_enabled: false,
  page_border_color: '#e2e8f0',
  header_alignment: 'left',
  show_logo: true,
  logo_width_mm: 35,
  show_company_name: true,
  show_company_details: true,
  language: 'en',
  header_text: '',
  footer_text: 'Thank you for your business.',
  footer_page_number: true,
  section_order: PDF_TEMPLATE_SECTIONS.map(([key]) => key),
  visibility: Object.fromEntries(PDF_TEMPLATE_SECTIONS.map(([key]) => [key, true])),
  columns: PDF_TEMPLATE_COLUMNS.map(([key]) => key),
  column_labels: {},
  column_widths: {
    description: 35, hsn_sac: 10, quantity: 7, unit: 6,
    rate: 12, discount: 10, tax: 8, total: 12
  },
  column_alignments: {
    description: 'left', hsn_sac: 'center', quantity: 'right',
    unit: 'center', rate: 'right', discount: 'right', tax: 'right', total: 'right'
  },
  totals_visibility: {
    subtotal: true, cgst: true, sgst: true, igst: true,
    tds_amount: true, total: true, balance_due: true
  },
  totals_labels: {},
  custom_text: ''
};

function pdfTemplateConfig(source) {
  const config = source || {};
  return {
    ...PDF_TEMPLATE_DEFAULT_CONFIG,
    ...config,
    custom_page_size: { ...PDF_TEMPLATE_DEFAULT_CONFIG.custom_page_size, ...(config.custom_page_size || {}) },
    margins: { ...PDF_TEMPLATE_DEFAULT_CONFIG.margins, ...(config.margins || {}) },
    visibility: { ...PDF_TEMPLATE_DEFAULT_CONFIG.visibility, ...(config.visibility || {}) },
    totals_visibility: { ...PDF_TEMPLATE_DEFAULT_CONFIG.totals_visibility, ...(config.totals_visibility || {}) },
    totals_labels: { ...PDF_TEMPLATE_DEFAULT_CONFIG.totals_labels, ...(config.totals_labels || {}) },
    column_widths: { ...PDF_TEMPLATE_DEFAULT_CONFIG.column_widths, ...(config.column_widths || {}) },
    column_alignments: { ...PDF_TEMPLATE_DEFAULT_CONFIG.column_alignments, ...(config.column_alignments || {}) },
    section_order: Array.isArray(config.section_order) ? config.section_order.slice() : PDF_TEMPLATE_DEFAULT_CONFIG.section_order.slice(),
    columns: Array.isArray(config.columns) ? config.columns.slice() : PDF_TEMPLATE_DEFAULT_CONFIG.columns.slice(),
    column_labels: { ...(config.column_labels || {}) }
  };
}

function pdfTemplateRenderUrl(module, documentId, templateId, download = false) {
  const params = new URLSearchParams();
  if (templateId) params.set('template_id', templateId);
  if (download) params.set('download', '1');
  const query = params.toString();
  return `/api/pdf-templates/${encodeURIComponent(module)}/${encodeURIComponent(documentId)}/render/${query ? `?${query}` : ''}`;
}

window.openPdfTemplatePreview = async function openPdfTemplatePreview(module, documentId, templateId) {
  if (!PDF_TEMPLATE_MODULES.some(entry => entry.key === module)) {
    toast('PDF preview is not available for this document type.', 'error');
    return;
  }
  let templates;
  try {
    const response = await api(`/pdf-templates/?module=${encodeURIComponent(module)}`);
    templates = response.templates || [];
  } catch (error) {
    toast(error.message || 'Unable to load PDF templates.', 'error');
    return;
  }
  if (!templates.length) {
    toast('No PDF templates are available for this module.', 'error');
    return;
  }
  const selected = templates.find(item => String(item.id) === String(templateId))
    || templates.find(item => item.is_default)
    || templates[0];
  const overlay = document.createElement('div');
  overlay.className = 'pdf-template-preview-overlay';
  overlay.innerHTML = `
    <section class="pdf-template-preview-dialog" role="dialog" aria-modal="true" aria-label="PDF Preview">
      <header class="pdf-template-preview-header">
        <div>
          <strong>PDF Preview</strong>
          <span>${esc((PDF_TEMPLATE_MODULES.find(entry => entry.key === module) || {}).label || module)} · ${esc(String(documentId))}</span>
        </div>
        <div class="pdf-template-preview-actions">
          <label class="pdf-template-select-label">Template
            <select class="form-control" id="pdfPreviewTemplateSelect" aria-label="PDF template">
              ${templates.map(item => `<option value="${item.id}" ${String(item.id) === String(selected.id) ? 'selected' : ''}>${esc(item.name)}${item.is_default ? ' (Default)' : ''}</option>`).join('')}
            </select>
          </label>
          <button type="button" class="btn" data-pdf-preview-action="zoom-out" title="Zoom out">−</button>
          <button type="button" class="btn" data-pdf-preview-action="zoom-in" title="Zoom in">+</button>
          <button type="button" class="btn" data-pdf-preview-action="fit-page">Fit page</button>
          <button type="button" class="btn" data-pdf-preview-action="fit-width">Fit width</button>
          <a class="btn" id="pdfPreviewDownload" href="${pdfTemplateRenderUrl(module, documentId, selected.id, true)}">Download PDF</a>
          <button type="button" class="btn" data-pdf-preview-action="print">Print</button>
          <button type="button" class="btn" data-pdf-preview-action="customize">Customize</button>
          <button type="button" class="btn" data-pdf-preview-action="close" aria-label="Close preview">×</button>
        </div>
      </header>
      <iframe class="pdf-template-preview-frame" title="Generated PDF document"></iframe>
    </section>
  `;
  document.body.appendChild(overlay);
  const frame = overlay.querySelector('.pdf-template-preview-frame');
  let zoom = 'page-fit';
  const updateFrame = () => {
    const selectedId = overlay.querySelector('#pdfPreviewTemplateSelect').value;
    frame.src = `${pdfTemplateRenderUrl(module, documentId, selectedId)}#zoom=${zoom}`;
    overlay.querySelector('#pdfPreviewDownload').href = pdfTemplateRenderUrl(module, documentId, selectedId, true);
  };
  updateFrame();

  let escapeHandler;
  const close = () => {
    overlay.remove();
    if (escapeHandler) document.removeEventListener('keydown', escapeHandler);
  };
  overlay.addEventListener('click', event => {
    if (event.target === overlay) close();
    const action = event.target.closest('[data-pdf-preview-action]')?.dataset.pdfPreviewAction;
    if (!action) return;
    if (action === 'close') close();
    if (action === 'zoom-in') { zoom = '125'; updateFrame(); }
    if (action === 'zoom-out') { zoom = '75'; updateFrame(); }
    if (action === 'fit-page') { zoom = 'page-fit'; updateFrame(); }
    if (action === 'fit-width') { zoom = 'page-width'; updateFrame(); }
    if (action === 'print') {
      try { frame.contentWindow.print(); } catch (error) { toast('Use the PDF viewer print control to print this document.', 'error'); }
    }
    if (action === 'customize') {
      window.__pdfTemplateEditId = overlay.querySelector('#pdfPreviewTemplateSelect').value;
      close();
      location.hash = '#/settings/pdf-templates';
    }
  });
  overlay.querySelector('#pdfPreviewTemplateSelect').addEventListener('change', updateFrame);
  escapeHandler = event => {
    if (event.key === 'Escape') {
      close();
      document.removeEventListener('keydown', escapeHandler);
    }
  };
  document.addEventListener('keydown', escapeHandler);
};

window.renderPdfTemplatesPage = async function renderPdfTemplatesPage(container) {
  let templates = [];
  let editor = null;
  let previewDocuments = [];

  function displayDate(value) {
    if (!value) return '—';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString();
  }

  async function loadTemplates() {
    const response = await api('/pdf-templates/');
    templates = response.templates || [];
  }

  function templateCard(template) {
    const moduleLabel = PDF_TEMPLATE_MODULES.find(item => item.key === template.module_type)?.label || template.module_type;
    const color = template.configuration?.primary_color || '#1a56db';
    return `
      <article class="pdf-template-card">
        <div class="pdf-template-card-swatch" style="--template-color:${esc(color)}"></div>
        <div class="pdf-template-card-content">
          <div class="pdf-template-card-title">
            <h3>${esc(template.name)}</h3>
            ${template.is_default ? '<span class="pdf-template-default-badge">Default</span>' : ''}
          </div>
          <p>${esc(template.description || 'No description')}</p>
          <div class="pdf-template-card-meta">
            <span>${esc(moduleLabel)}</span>
            <span>${template.is_system ? 'System template' : 'Custom template'}</span>
            <span>Modified ${esc(displayDate(template.updated_at))}</span>
            <span>Created ${esc(displayDate(template.created_at))}</span>
          </div>
        </div>
        <div class="pdf-template-card-actions">
          <button type="button" class="btn" data-template-action="preview" data-template-id="${template.id}">Preview / Edit</button>
          <button type="button" class="btn" data-template-action="duplicate" data-template-id="${template.id}">Duplicate</button>
          ${!template.is_default ? `<button type="button" class="btn" data-template-action="default" data-template-id="${template.id}">Set Default</button>` : ''}
          <button type="button" class="btn" data-template-action="export" data-template-id="${template.id}">Export</button>
          ${!template.is_system ? `<button type="button" class="btn danger" data-template-action="delete" data-template-id="${template.id}">Delete</button>` : ''}
        </div>
      </article>
    `;
  }

  function renderList() {
    container.innerHTML = `
      <div class="settings-page-header">
        <div class="settings-page-header-left">
          <h1>PDF Templates</h1>
          <p>Manage templates by document type. Preview and download use generated PDFs from saved transactions.</p>
        </div>
        <div class="settings-page-header-right">
          <button type="button" class="btn-primary" id="pdfTemplateCreate">+ Create New</button>
        </div>
      </div>
      <div class="pdf-template-list">
        ${templates.length ? templates.map(templateCard).join('') : '<div class="settings-form-card">No PDF templates found.</div>'}
      </div>
    `;
    container.querySelector('#pdfTemplateCreate').addEventListener('click', () => {
      editor = {
        id: null, name: '', description: '', module_type: 'invoices',
        is_default: false, configuration: pdfTemplateConfig()
      };
      renderEditor();
    });
    container.querySelectorAll('[data-template-action]').forEach(button => {
      button.addEventListener('click', async () => {
        const template = templates.find(item => String(item.id) === button.dataset.templateId);
        if (!template) return;
        const action = button.dataset.templateAction;
        if (action === 'preview') {
          editor = { ...template, configuration: pdfTemplateConfig(template.configuration) };
          await renderEditor();
        } else if (action === 'default') {
          try {
            await api(`/pdf-templates/${template.id}/default/`, { method: 'POST', body: {} });
            toast('Default template updated.', 'success');
            await reload();
          } catch (error) { toast(error.message || 'Failed to set the default template.', 'error'); }
        } else if (action === 'duplicate') {
          let name = `Copy of ${template.name}`;
          let suffix = 2;
          while (templates.some(item => item.module_type === template.module_type && item.name === name)) {
            name = `Copy of ${template.name} (${suffix++})`;
          }
          try {
            const response = await api(`/pdf-templates/${template.id}/duplicate/`, { method: 'POST', body: { name } });
            toast('Template duplicated.', 'success');
            await loadTemplates();
            editor = { ...response.template, configuration: pdfTemplateConfig(response.template.configuration) };
            await renderEditor();
          } catch (error) { toast(error.message || 'Failed to duplicate the template.', 'error'); }
        } else if (action === 'delete') {
          if (!window.confirm(`Delete "${template.name}"?`)) return;
          try {
            await api(`/pdf-templates/${template.id}/`, { method: 'DELETE' });
            toast('Template deleted.', 'success');
            await reload();
          } catch (error) { toast(error.message || 'Failed to delete the template.', 'error'); }
        } else if (action === 'export') {
          const blob = new Blob([JSON.stringify(template, null, 2)], { type: 'application/json' });
          const link = document.createElement('a');
          link.href = URL.createObjectURL(blob);
          link.download = `${template.name.replace(/[^a-z0-9_-]+/gi, '-')}-template.json`;
          link.click();
          URL.revokeObjectURL(link.href);
        }
      });
    });
  }

  async function loadDocuments(module) {
    const response = await api(`${module}/?page_size=100&ordering=-date`);
    return Array.isArray(response) ? response : (response.results || []);
  }

  function readConfiguration() {
    const sectionList = container.querySelector('#pdfTemplateSections');
    const columnList = container.querySelector('#pdfTemplateColumns');
    const visibility = {};
    container.querySelectorAll('[data-section-visible]').forEach(input => {
      visibility[input.dataset.sectionVisible] = input.checked;
    });
    const columns = Array.from(container.querySelectorAll('[data-column-visible]:checked'))
      .map(input => input.dataset.columnVisible);
    const columnLabels = {};
    container.querySelectorAll('[data-column-label]').forEach(input => {
      if (input.value.trim()) columnLabels[input.dataset.columnLabel] = input.value.trim();
    });
    return {
      page_size: container.querySelector('#pdfTemplatePageSize').value,
      custom_page_size: {
        width: Number(container.querySelector('#pdfTemplateCustomWidth').value),
        height: Number(container.querySelector('#pdfTemplateCustomHeight').value)
      },
      orientation: container.querySelector('#pdfTemplateOrientation').value,
      margins: {
        top: Number(container.querySelector('#pdfTemplateMarginTop').value),
        right: Number(container.querySelector('#pdfTemplateMarginRight').value),
        bottom: Number(container.querySelector('#pdfTemplateMarginBottom').value),
        left: Number(container.querySelector('#pdfTemplateMarginLeft').value)
      },
      font_family: container.querySelector('#pdfTemplateFont').value,
      font_size: Number(container.querySelector('#pdfTemplateFontSize').value),
      heading_size: Number(container.querySelector('#pdfTemplateHeadingSize').value),
      table_padding: Number(container.querySelector('#pdfTemplateTablePadding').value),
      section_spacing_mm: Number(container.querySelector('#pdfTemplateSectionSpacing').value),
      primary_color: container.querySelector('#pdfTemplateColor').value,
      body_color: container.querySelector('#pdfTemplateBodyColor').value,
      heading_color: container.querySelector('#pdfTemplateHeadingColor').value,
      page_background: container.querySelector('#pdfTemplateBackground').value,
      page_border_enabled: container.querySelector('#pdfTemplateBorderEnabled').checked,
      page_border_color: container.querySelector('#pdfTemplateBorderColor').value,
      header_alignment: container.querySelector('#pdfTemplateHeaderAlignment').value,
      show_logo: container.querySelector('#pdfTemplateShowLogo').checked,
      logo_width_mm: Number(container.querySelector('#pdfTemplateLogoWidth').value),
      show_company_name: container.querySelector('#pdfTemplateShowCompanyName').checked,
      show_company_details: container.querySelector('#pdfTemplateShowCompanyDetails').checked,
      language: container.querySelector('#pdfTemplateLanguage').value,
      header_text: container.querySelector('#pdfTemplateHeader').value,
      footer_text: container.querySelector('#pdfTemplateFooter').value,
      footer_page_number: container.querySelector('#pdfTemplatePageNumber').checked,
      custom_text: container.querySelector('#pdfTemplateCustomText').value,
      section_order: Array.from(sectionList.querySelectorAll('[data-sort-section]')).map(row => row.dataset.sortSection),
      visibility,
      columns: Array.from(columnList.querySelectorAll('[data-sort-column]'))
        .filter(row => row.querySelector('[data-column-visible]').checked)
        .map(row => row.dataset.sortColumn)
        .filter(key => columns.includes(key)),
      column_labels: columnLabels,
      column_widths: Object.fromEntries(
        Array.from(container.querySelectorAll('[data-column-width]'))
          .map(input => [input.dataset.columnWidth, Number(input.value)])
      ),
      column_alignments: Object.fromEntries(
        Array.from(container.querySelectorAll('[data-column-alignment]'))
          .map(select => [select.dataset.columnAlignment, select.value])
      ),
      totals_visibility: Object.fromEntries(
        Array.from(container.querySelectorAll('[data-total-visible]'))
          .map(input => [input.dataset.totalVisible, input.checked])
      ),
      totals_labels: Object.fromEntries(
        Array.from(container.querySelectorAll('[data-total-label]'))
          .filter(input => input.value.trim())
          .map(input => [input.dataset.totalLabel, input.value.trim()])
      )
    };
  }

  async function updateInlinePreview() {
    const frame = container.querySelector('#pdfTemplateInlinePreview');
    const record = container.querySelector('#pdfTemplateDocument');
    if (!frame || !record || !editor.id || !record.value) {
      if (frame) frame.removeAttribute('src');
      return;
    }
    frame.src = pdfTemplateRenderUrl(editor.module_type, record.value, editor.id);
  }

  async function renderEditor() {
    const config = pdfTemplateConfig(editor.configuration);
    const order = [...config.section_order, ...PDF_TEMPLATE_SECTIONS.map(([key]) => key)]
      .filter((key, index, list) => PDF_TEMPLATE_SECTIONS.some(([section]) => section === key) && list.indexOf(key) === index);
    container.innerHTML = `
      <div class="settings-page-header">
        <div class="settings-page-header-left">
          <h1>${editor.id ? 'Edit PDF Template' : 'Create PDF Template'}</h1>
          <p>Arrange sections, set visibility and adjust page and item-table properties.</p>
        </div>
        <div class="settings-page-header-right">
          <button type="button" class="btn" id="pdfTemplateBack">Back to Templates</button>
          <button type="button" class="btn-primary" id="pdfTemplateSave">Save Template</button>
        </div>
      </div>
      <div class="pdf-template-editor-meta">
        <label>Template Name<input class="form-control" id="pdfTemplateName" maxlength="120" value="${esc(editor.name)}" required></label>
        <label>Description<input class="form-control" id="pdfTemplateDescription" maxlength="2000" value="${esc(editor.description || '')}"></label>
        <label>Document Type<select class="form-control" id="pdfTemplateModule">${PDF_TEMPLATE_MODULES.map(item => `<option value="${item.key}" ${item.key === editor.module_type ? 'selected' : ''}>${esc(item.label)}</option>`).join('')}</select></label>
        <label class="pdf-template-default-toggle"><input type="checkbox" id="pdfTemplateDefault" ${editor.is_default ? 'checked' : ''}> Set as module default</label>
      </div>
      <div class="pdf-template-editor-grid">
        <section class="pdf-template-editor-panel">
          <h2>Elements</h2>
          <p>Drag sections to rearrange them. Use the checkbox to show or hide each section.</p>
          <div class="pdf-template-sort-list" id="pdfTemplateSections">
            ${order.map(key => {
              const label = PDF_TEMPLATE_SECTIONS.find(([section]) => section === key)[1];
              return `<div class="pdf-template-sort-row" draggable="true" data-sort-section="${key}"><span class="pdf-template-drag-handle" aria-hidden="true">⋮⋮</span><label><input type="checkbox" data-section-visible="${key}" ${config.visibility[key] ? 'checked' : ''}> ${esc(label)}</label></div>`;
            }).join('')}
          </div>
        </section>
        <section class="pdf-template-editor-canvas">
          <div class="pdf-template-canvas-toolbar">
            <label>Preview real transaction
              <select class="form-control" id="pdfTemplateDocument"><option value="">Select a saved transaction</option></select>
            </label>
            <button type="button" class="btn" id="pdfTemplatePreview" ${editor.id ? '' : 'disabled'}>Open PDF Preview</button>
            ${editor.id ? `<a class="btn" id="pdfTemplateDownload">Download PDF</a>` : ''}
          </div>
          ${editor.id ? '<iframe id="pdfTemplateInlinePreview" title="Live generated PDF preview"></iframe>' : '<div class="pdf-template-preview-empty">Save this template, then choose a saved transaction to preview the generated PDF.</div>'}
        </section>
        <section class="pdf-template-editor-panel pdf-template-properties">
          <h2>Properties</h2>
          <div class="pdf-template-property-grid">
            <label>Page Size<select class="form-control" id="pdfTemplatePageSize">${['A4', 'A5', 'Letter', 'Legal', 'Custom'].map(size => `<option ${config.page_size === size ? 'selected' : ''}>${size}</option>`).join('')}</select></label>
            <label>Orientation<select class="form-control" id="pdfTemplateOrientation"><option value="portrait" ${config.orientation === 'portrait' ? 'selected' : ''}>Portrait</option><option value="landscape" ${config.orientation === 'landscape' ? 'selected' : ''}>Landscape</option></select></label>
            <label>Font<select class="form-control" id="pdfTemplateFont">${['Helvetica', 'Times-Roman', 'Courier', 'Vera'].map(font => `<option value="${font}" ${config.font_family === font ? 'selected' : ''}>${font}</option>`).join('')}</select></label>
            <label>Font Size<input type="number" class="form-control" id="pdfTemplateFontSize" min="7" max="16" value="${config.font_size}"></label>
            <label>Heading Size<input type="number" class="form-control" id="pdfTemplateHeadingSize" min="10" max="28" value="${config.heading_size}"></label>
            <label>Table Padding (pt)<input type="number" class="form-control" id="pdfTemplateTablePadding" min="1" max="12" step="0.5" value="${config.table_padding}"></label>
            <label>Section Spacing (mm)<input type="number" class="form-control" id="pdfTemplateSectionSpacing" min="2" max="20" step="1" value="${config.section_spacing_mm}"></label>
          </div>
          <div class="pdf-template-property-grid">
            <label>Custom Width (mm)<input type="number" class="form-control" id="pdfTemplateCustomWidth" min="100" max="500" value="${config.custom_page_size.width}"></label>
            <label>Custom Height (mm)<input type="number" class="form-control" id="pdfTemplateCustomHeight" min="100" max="500" value="${config.custom_page_size.height}"></label>
            <label>Template Language<select class="form-control" id="pdfTemplateLanguage" title="Indian languages use a script-compatible server font">${[['en', 'English'], ['hi', 'Hindi'], ['ml', 'Malayalam'], ['ta', 'Tamil'], ['kn', 'Kannada']].map(([value, label]) => `<option value="${value}" ${config.language === value ? 'selected' : ''}>${label}</option>`).join('')}</select><small>Indian languages use script-compatible fonts.</small></label>
            <label>Header Alignment<select class="form-control" id="pdfTemplateHeaderAlignment">${['left', 'center', 'right'].map(value => `<option value="${value}" ${config.header_alignment === value ? 'selected' : ''}>${value[0].toUpperCase() + value.slice(1)}</option>`).join('')}</select></label>
          </div>
          <h3>Margins (mm)</h3>
          <div class="pdf-template-property-grid pdf-template-margins">
            ${['top', 'right', 'bottom', 'left'].map(edge => `<label>${edge[0].toUpperCase() + edge.slice(1)}<input type="number" class="form-control" id="pdfTemplateMargin${edge[0].toUpperCase() + edge.slice(1)}" min="5" max="40" step="1" value="${config.margins[edge]}"></label>`).join('')}
          </div>
          <label>Primary Color<input type="color" class="form-control pdf-template-color" id="pdfTemplateColor" value="${esc(config.primary_color)}"></label>
          <div class="pdf-template-property-grid">
            <label>Body Text Color<input type="color" class="form-control pdf-template-color" id="pdfTemplateBodyColor" value="${esc(config.body_color)}"></label>
            <label>Heading Color<input type="color" class="form-control pdf-template-color" id="pdfTemplateHeadingColor" value="${esc(config.heading_color)}"></label>
            <label>Page Background<input type="color" class="form-control pdf-template-color" id="pdfTemplateBackground" value="${esc(config.page_background)}"></label>
            <label>Page Border Color<input type="color" class="form-control pdf-template-color" id="pdfTemplateBorderColor" value="${esc(config.page_border_color)}"></label>
          </div>
          <label><input type="checkbox" id="pdfTemplateBorderEnabled" ${config.page_border_enabled ? 'checked' : ''}> Show page border</label>
          <div class="pdf-template-property-grid">
            <label><input type="checkbox" id="pdfTemplateShowLogo" ${config.show_logo ? 'checked' : ''}> Show company logo</label>
            <label>Logo Width (mm)<input type="number" class="form-control" id="pdfTemplateLogoWidth" min="10" max="80" value="${config.logo_width_mm}"></label>
            <label><input type="checkbox" id="pdfTemplateShowCompanyName" ${config.show_company_name ? 'checked' : ''}> Show company name</label>
            <label><input type="checkbox" id="pdfTemplateShowCompanyDetails" ${config.show_company_details ? 'checked' : ''}> Show company details</label>
          </div>
          <label>Header Text<input class="form-control" id="pdfTemplateHeader" maxlength="240" value="${esc(config.header_text)}"></label>
          <label>Footer Text<input class="form-control" id="pdfTemplateFooter" maxlength="500" value="${esc(config.footer_text)}"></label>
          <label><input type="checkbox" id="pdfTemplatePageNumber" ${config.footer_page_number ? 'checked' : ''}> Show page numbers</label>
          <label>Custom Text<textarea class="form-control" id="pdfTemplateCustomText" maxlength="2000" rows="3">${esc(config.custom_text)}</textarea></label>
          <h3>Totals</h3>
          <div class="pdf-template-sort-list">
            ${[['subtotal', 'Subtotal'], ['cgst', 'CGST'], ['sgst', 'SGST'], ['igst', 'IGST'], ['tds_amount', 'TDS'], ['adjustment', 'Adjustment'], ['total', 'Total'], ['balance_due', 'Balance Due']].map(([key, label]) => `<div class="pdf-template-column-row"><input type="checkbox" data-total-visible="${key}" ${config.totals_visibility[key] !== false ? 'checked' : ''}><input class="form-control" data-total-label="${key}" value="${esc(config.totals_labels[key] || label)}" aria-label="${label} label"></div>`).join('')}
          </div>
          <h3>Item Table Columns</h3>
          <p>Drag to reorder columns. Toggle visibility, edit labels, set relative widths, and choose alignment.</p>
          <div class="pdf-template-sort-list" id="pdfTemplateColumns">
            ${[...config.columns, ...PDF_TEMPLATE_COLUMNS.map(([key]) => key)].filter((key, index, list) => PDF_TEMPLATE_COLUMNS.some(([column]) => column === key) && list.indexOf(key) === index).map(key => {
              const label = PDF_TEMPLATE_COLUMNS.find(([column]) => column === key)[1];
              return `<div class="pdf-template-column-row pdf-template-column-settings-row" draggable="true" data-sort-column="${key}"><span class="pdf-template-drag-handle" aria-hidden="true">⋮⋮</span><input type="checkbox" data-column-visible="${key}" ${config.columns.includes(key) ? 'checked' : ''}><input class="form-control" data-column-label="${key}" value="${esc(config.column_labels[key] || label)}" aria-label="${esc(label)} label"><input class="form-control" type="number" data-column-width="${key}" min="5" max="80" step="1" value="${esc(config.column_widths[key])}" title="Relative width" aria-label="${esc(label)} width"><select class="form-control" data-column-alignment="${key}" title="Text alignment" aria-label="${esc(label)} alignment">${['left', 'center', 'right'].map(alignment => `<option value="${alignment}" ${config.column_alignments[key] === alignment ? 'selected' : ''}>${alignment}</option>`).join('')}</select></div>`;
            }).join('')}
          </div>
        </section>
      </div>
    `;

    container.querySelector('#pdfTemplateBack').addEventListener('click', () => { editor = null; renderList(); });
    container.querySelector('#pdfTemplateModule').addEventListener('change', async event => {
      editor.module_type = event.target.value;
      previewDocuments = [];
      await refreshDocumentOptions();
    });

    container.querySelectorAll('[data-sort-section], [data-sort-column]').forEach(row => {
      row.addEventListener('dragstart', event => {
        event.dataTransfer.setData('text/plain', row.dataset.sortSection || row.dataset.sortColumn);
        event.dataTransfer.effectAllowed = 'move';
      });
      row.addEventListener('dragover', event => { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; });
      row.addEventListener('drop', event => {
        event.preventDefault();
        const draggedKey = event.dataTransfer.getData('text/plain');
        const dragged = container.querySelector(`[data-sort-section="${draggedKey}"], [data-sort-column="${draggedKey}"]`);
        if (dragged && dragged !== row && dragged.parentElement === row.parentElement) {
          row.parentElement.insertBefore(dragged, row);
        }
      });
    });

    async function refreshDocumentOptions() {
      const select = container.querySelector('#pdfTemplateDocument');
      if (!select) return;
      select.innerHTML = '<option value="">Loading transactions…</option>';
      try {
        previewDocuments = await loadDocuments(editor.module_type);
        select.innerHTML = '<option value="">Select a saved transaction</option>' + previewDocuments.map(doc => {
          const title = doc.number || doc.profile_name || `#${doc.id}`;
          const party = doc.customer_name || doc.vendor_name || doc.party || '';
          return `<option value="${doc.id}">${esc(title)}${party ? ` · ${esc(party)}` : ''}</option>`;
        }).join('');
        if (!previewDocuments.length) select.innerHTML = '<option value="">No saved transactions available</option>';
        await updateInlinePreview();
      } catch (error) {
        select.innerHTML = '<option value="">Unable to load transactions</option>';
        toast(error.message || 'Failed to load transactions for preview.', 'error');
      }
    }

    if (editor.id) {
      await refreshDocumentOptions();
      container.querySelector('#pdfTemplateDocument').addEventListener('change', async event => {
        await updateInlinePreview();
        const download = container.querySelector('#pdfTemplateDownload');
        if (download && event.target.value) {
          download.href = pdfTemplateRenderUrl(editor.module_type, event.target.value, editor.id, true);
        }
      });
      container.querySelector('#pdfTemplatePreview').addEventListener('click', () => {
        const documentId = container.querySelector('#pdfTemplateDocument').value;
        if (!documentId) {
          toast('Select a saved transaction to preview.', 'error');
          return;
        }
        window.openPdfTemplatePreview(editor.module_type, documentId, editor.id);
      });
    }

    container.querySelector('#pdfTemplateSave').addEventListener('click', async () => {
      const name = container.querySelector('#pdfTemplateName').value.trim();
      if (!name) {
        toast('Template name is required.', 'error');
        return;
      }
      const payload = {
        name,
        description: container.querySelector('#pdfTemplateDescription').value.trim(),
        module_type: container.querySelector('#pdfTemplateModule').value,
        is_default: container.querySelector('#pdfTemplateDefault').checked,
        configuration: readConfiguration()
      };
      try {
        const response = await api(editor.id ? `/pdf-templates/${editor.id}/` : '/pdf-templates/', {
          method: editor.id ? 'PUT' : 'POST',
          body: payload
        });
        editor = { ...response.template, configuration: pdfTemplateConfig(response.template.configuration) };
        toast('PDF template saved.', 'success');
        await loadTemplates();
        await renderEditor();
      } catch (error) {
        toast(error.message || 'Failed to save the PDF template.', 'error');
      }
    });
  }

  async function reload() {
    try {
      await loadTemplates();
      renderList();
    } catch (error) {
      container.innerHTML = `<div class="settings-page-header"><div><h1>PDF Templates</h1><p class="error">${esc(error.message || 'Unable to load PDF templates.')}</p></div></div>`;
    }
  }

  const requestedId = window.__pdfTemplateEditId;
  window.__pdfTemplateEditId = null;
  try {
    await loadTemplates();
    if (requestedId) {
      const requestedTemplate = templates.find(item => String(item.id) === String(requestedId));
      if (requestedTemplate) {
        editor = { ...requestedTemplate, configuration: pdfTemplateConfig(requestedTemplate.configuration) };
        await renderEditor();
        return;
      }
    }
    renderList();
  } catch (error) {
    container.innerHTML = `<div class="settings-page-header"><div><h1>PDF Templates</h1><p class="error">${esc(error.message || 'Unable to load PDF templates.')}</p></div></div>`;
  }
};
