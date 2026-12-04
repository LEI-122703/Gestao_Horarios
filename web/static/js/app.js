const toggle = document.querySelector('.menu-button');
const sidebar = document.querySelector('.sidebar');

if (toggle && sidebar) {
  const narrow = window.matchMedia('(max-width: 900px)');
  document.body.classList.add('has-menu-toggle');

  function setOpen(open) {
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Fechar navegação' : 'Abrir navegação');
    sidebar.classList.toggle('open', open);
  }

  toggle.addEventListener('click', () => {
    const opening = toggle.getAttribute('aria-expanded') !== 'true';
    setOpen(opening);
    if (opening) sidebar.querySelector('nav a')?.focus();
  });
  narrow.addEventListener('change', () => setOpen(false));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
      setOpen(false);
      toggle.focus();
    }
  });
}

document.addEventListener('submit', (event) => {
  const prompt = event.target.dataset.confirm;
  if (prompt && !window.confirm(prompt)) {
    event.preventDefault();
    return;
  }
  if (!event.defaultPrevented) {
    document.body.classList.add('loading');
    event.submitter?.setAttribute('aria-busy', 'true');
  }
});

window.addEventListener('pageshow', () => {
  document.body.classList.remove('loading');
  document.querySelectorAll('button[aria-busy=true]').forEach((button) => button.removeAttribute('aria-busy'));
});

document.querySelectorAll('[data-catalog]').forEach((picker) => {
  const search = picker.querySelector('[data-catalog-search]');
  const select = picker.querySelector('[data-catalog-select]');
  const status = picker.querySelector('[data-catalog-state]');
  let controller, delay;

  async function load() {
    controller?.abort();
    controller = new AbortController();
    const active = controller;
    const picked = new Map(Array.from(select.selectedOptions).filter((option) => option.value)
      .map((option) => [option.value, option.textContent]));
    const path = new URL(picker.dataset.catalog, window.location.origin);
    path.searchParams.set('pesquisa', search.value);
    status.textContent = 'A pesquisar…';
    try {
      const response = await fetch(path, {signal: active.signal});
      if (!response.ok || response.redirected) throw new Error('Catálogo indisponível');
      const data = await response.json();
      if (active.signal.aborted) return;
      select.replaceChildren();
      if (!select.multiple) select.add(new Option('Selecionar', ''));
      for (const [value, name] of picked) select.add(new Option(name, value, true, true));
      for (const item of data.items) {
        if (!picked.has(item.id)) select.add(new Option(item.name, item.id));
      }
      status.textContent = data.next_page ? 'Refine a pesquisa para ver mais resultados.' :
        (data.items.length ? '' : 'Sem resultados.');
    } catch (error) {
      if (!active.signal.aborted) status.textContent = 'Catálogo temporariamente indisponível.';
    }
  }

  search.addEventListener('focus', load, {once: true});
  search.addEventListener('input', () => {
    clearTimeout(delay);
    controller?.abort();
    delay = setTimeout(load, 220);
  });
});

document.querySelectorAll('.week[data-first]').forEach((calendar) => {
  const first = Number(calendar.dataset.first) * 3600;
  const duration = (Number(calendar.dataset.last) - Number(calendar.dataset.first)) * 3600;
  calendar.style.setProperty('--hour-count', String(duration / 3600));
  calendar.querySelectorAll('.day').forEach((day) => {
    const count = Number(day.dataset.lanes);
    day.querySelectorAll('.lesson-block').forEach((lesson) => {
      const begin = Number(lesson.dataset.begin);
      const end = Number(lesson.dataset.end);
      lesson.style.setProperty('--start', 100 * (begin - first) / duration + '%');
      lesson.style.setProperty('--duration', 100 * (end - begin) / duration + '%');
      lesson.style.setProperty('--left', 100 * Number(lesson.dataset.lane) / count + '%');
      lesson.style.setProperty('--width', 100 / count + '%');
      const colour = [...lesson.dataset.colour].reduce((sum, char) => (sum * 31 + char.codePointAt(0)) >>> 0, 0) % 4;
      lesson.classList.add('uc-' + colour);
    });
  });
  calendar.classList.add('calendar-enhanced');
});

const job = document.querySelector('[data-job-status]');
if (job) {
  const label = job.querySelector('[data-job-label]');
  async function poll() {
    if (!document.hidden) {
      try {
        const response = await fetch(job.dataset.jobStatus);
        if (response.redirected || !response.ok) return;
        const result = await response.json();
        if (!['pendente', 'execucao'].includes(result.estado)) {
          window.location.reload();
          return;
        }
        if (label.textContent !== result.designacao) label.textContent = result.designacao;
      } catch {
        // A ligação pode recuperar. O botão de atualização permanece disponível.
      }
    }
    setTimeout(poll, 3500);
  }
  setTimeout(poll, 2500);
}

document.querySelectorAll('[data-repeatable]').forEach((section) => {
  const rows = section.querySelector('[data-rows]');
  const add = section.querySelector('[data-add-row]');
  add.addEventListener('click', () => {
    if (rows.children.length >= 50) return;
    rows.append(section.querySelector('template').content.cloneNode(true));
    rows.lastElementChild.querySelector('input, select')?.focus();
    add.disabled = rows.children.length >= 50;
  });
  rows.addEventListener('click', (event) => {
    if (event.target.matches('[data-remove-row]')) {
      event.target.closest('[data-row]').remove();
      add.disabled = false;
      add.focus();
    }
  });
});

const library = document.querySelector('[data-publications]');
if (library) {
  const search = library.querySelector('[data-publication-search]');
  const options = library.querySelector('[data-publication-options]');
  const chosen = library.querySelector('[data-publication-selected]');
  const status = library.querySelector('[data-publication-status]');
  const previous = library.querySelector('[data-publication-prev]');
  const following = library.querySelector('[data-publication-next]');
  const pageLabel = library.querySelector('[data-publication-page]');
  const selected = new Map();
  let page = 1, controller, debounce;

  function showSelected() {
    chosen.replaceChildren();
    for (const [id, label] of selected) {
      const line = document.createElement('li');
      const hidden = document.createElement('input');
      Object.assign(hidden, {type: 'hidden', name: 'execucoes', value: id});
      const remove = document.createElement('button');
      Object.assign(remove, {type: 'button', textContent: 'Remover', className: 'button secondary'});
      remove.setAttribute('aria-label', 'Remover ' + label);
      remove.addEventListener('click', () => {
        selected.delete(id);
        showSelected();
        const option = Array.from(options.querySelectorAll('input')).find((entry) => entry.value === id);
        if (option) option.checked = false;
        (option || search).focus();
      });
      line.append(hidden, document.createTextNode(label), remove);
      chosen.append(line);
    }
    status.textContent = selected.size + ' de 10 selecionadas.';
  }

  async function showPage(number) {
    controller?.abort();
    const active = new AbortController();
    controller = active;
    const path = new URL(library.dataset.publications, location.origin);
    path.searchParams.set('pagina', number);
    path.searchParams.set('pesquisa', search.value);
    options.setAttribute('aria-busy', 'true');
    previous.disabled = following.disabled = true;
    try {
      const response = await fetch(path, {signal: active.signal});
      if (response.redirected || !response.ok) throw new Error('Publicações indisponíveis');
      const data = await response.json();
      if (active.signal.aborted) return;
      page = data.page;
      options.replaceChildren();
      for (const item of data.items) {
        const wrapper = document.createElement('label');
        wrapper.className = 'check record-option';
        const checkbox = document.createElement('input');
        Object.assign(checkbox, {type: 'checkbox', value: item.id, checked: selected.has(item.id)});
        const title = [item.name, item.authors, item.scope, 'Revisão ' + item.revision].filter(Boolean).join(' · ');
        checkbox.addEventListener('change', () => {
          if (checkbox.checked && selected.size === 10) {
            checkbox.checked = false;
            status.textContent = 'Já selecionou o máximo de dez avaliações.';
          } else {
            if (checkbox.checked) selected.set(item.id, title);
            else selected.delete(item.id);
            showSelected();
          }
        });
        wrapper.append(checkbox, document.createTextNode(title));
        options.append(wrapper);
      }
      if (!data.items.length) options.textContent = 'Sem avaliações nesta pesquisa.';
      pageLabel.textContent = 'Página ' + page;
      previous.disabled = page <= 1;
      following.disabled = !data.has_next;
    } catch {
      if (!active.signal.aborted) options.textContent = 'Não foi possível consultar as avaliações.';
    } finally {
      if (!active.signal.aborted) options.removeAttribute('aria-busy');
    }
  }
  search.addEventListener('input', () => {
    clearTimeout(debounce);
    controller?.abort();
    debounce = setTimeout(() => showPage(1), 250);
  });
  previous.addEventListener('click', () => showPage(page - 1));
  following.addEventListener('click', () => showPage(page + 1));
  showSelected();
  showPage(1);
}

const classInput = document.querySelector('[data-class-catalog]');
if (classInput) {
  let delayed;
  let controller;
  classInput.addEventListener('input', () => {
    clearTimeout(delayed);
    controller?.abort();
    delayed = setTimeout(async () => {
      const active = new AbortController();
      controller = active;
      const endpoint = new URL(classInput.dataset.classCatalog, location.origin);
      endpoint.searchParams.set('pesquisa', classInput.value);
      const course = classInput.form.querySelector('select[name=curso]')?.value;
      if (course) endpoint.searchParams.set('curso', course);
      try {
        const response = await fetch(endpoint, {signal: active.signal});
        if (!response.ok || response.redirected) return;
        const data = await response.json();
        if (!active.signal.aborted) classInput.list.replaceChildren(...data.items.map((row) => new Option(row.name)));
      } catch {
        // A pesquisa por texto continua disponível.
      }
    }, 220);
  });
}
