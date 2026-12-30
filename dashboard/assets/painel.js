// SmartLight · Painel das casas
// 1. Vai buscar o país e o fuso de cada casa (nos.php) e o estado atual (ultimas.php).
// 2. Desenha a planta de cada casa; cada divisão acende com a intensidade do LED.
// 3. Ao clicar numa divisão, mostra o detalhe, o histórico de 24 h e o consumo de hoje.
'use strict';

const INTERVALO_MS = 15000;      // o estado atualiza ao mesmo ritmo a que os nós enviam
const ESCONDER_S = 86400;        // divisões sem leituras há mais de 24 h não aparecem
const P_100_MW = 17.9;           // potência de um LED a 100 %, em mW
const PAISES = { PT: 'Portugal', CH: 'Suíça' };

// Lugar de cada divisão na planta: [coluna, andar, largura, altura] numa grelha de 6 colunas e 2 andares.
// As divisões que não estão aqui são arrumadas automaticamente.
const PLANTAS = {
  no2: { corredor: [1, 1, 2, 2], quarto: [3, 1, 4, 2] },
};

let casas = {};         // no_id -> { pais, fuso }
let pacote = null;      // última resposta do estado
let escolhida = null;   // { no, div }
let grafico = null;
let graficoPrev = null;
let filtro = 'todos';    // país mostrado: 'todos', 'PT' ou 'CH'

const $ = (id) => document.getElementById(id);

// ---------- pequenas ajudas ----------
function el(tag, cls, txt) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt !== undefined) e.textContent = txt;
  return e;
}

function haQuanto(seg) {
  if (seg < 60) return `${Math.round(seg)} s`;
  if (seg < 3600) return `${Math.round(seg / 60)} min`;
  if (seg < 86400) return `${Math.round(seg / 3600)} h`;
  return `${Math.round(seg / 86400)} dias`;
}

function nomeCasa(no) {
  if (eMaquete(no)) return 'Maquete';
  const m = /^no(\d+)$/.exec(no);
  return m ? `Casa ${m[1]}` : no;
}

function nomeDiv(d) {
  return d.charAt(0).toUpperCase() + d.slice(1);
}

// Data local de uma casa (AAAA-MM-DD), no fuso dela
function dataLocal(fuso, ts) {
  return new Date(ts * 1000).toLocaleDateString('en-CA', { timeZone: fuso || 'Europe/Lisbon' });
}

// Dia seguinte a uma data AAAA-MM-DD (conta-se no calendário, por isso a mudança da hora não atrapalha)
function diaSeguinte(data) {
  const [a, m, d] = data.split('-').map(Number);
  return new Date(Date.UTC(a, m - 1, d + 1)).toISOString().slice(0, 10);
}

// Energia em mWh; a partir de 1000 mWh mostra-se em Wh, para não aparecerem números enormes
function energia(mWh) {
  return mWh >= 1000 ? `${(mWh / 1000).toFixed(2)} Wh` : `${mWh.toFixed(1)} mWh`;
}

function diaMes(data) {
  const [, m, d] = data.split('-');
  return `${d}/${m}`;
}

// Hora local de uma casa, a partir do fuso guardado no servidor
function horaLocal(fuso, ts) {
  const data = ts ? new Date(ts * 1000) : new Date();
  return data.toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit', timeZone: fuso || 'Europe/Lisbon' });
}

// Luz ambiente com a unidade certa para cada tipo de sensor
function textoLuz(l) {
  if (l.luz_raw === null || l.luz_raw === undefined) return 'sem leitura';
  const raw = Number(l.luz_raw);
  if (l.sensor_luz === 'lux') return `${Math.round(raw)} lx`;
  if (l.sensor_luz === 'digital') return raw === 1 ? 'escuro' : 'claro';
  return `${Math.round(raw / 4095 * 100)} %`;            // analógico: 0 a 4095, alto = claro
}

// ---------- pedidos ao dados.php ----------
async function pedir(params) {
  const r = await fetch('dados.php?' + new URLSearchParams(params), { cache: 'no-store' });
  if (r.status === 401) { location.href = 'login.php'; throw new Error('sessão terminada'); }   // inclui o fim da sessão por inatividade (RF05)
  const corpo = await r.json();
  if (!r.ok) throw new Error(corpo.erro || `erro ${r.status}`);
  return corpo;
}

// ---------- agrupar as leituras: casa -> divisão -> última leitura ----------
function agrupar(leituras, agora) {
  const porCasa = {};
  for (const l of leituras) {
    porCasa[l.no_id] = porCasa[l.no_id] || {};
    porCasa[l.no_id][l.divisao] = l;
  }
  // Esconde divisões paradas há mais de 24 h, se a casa tiver outras com leituras recentes
  for (const divs of Object.values(porCasa)) {
    const recente = Math.max(...Object.values(divs).map((l) => l.ts));
    if (agora - recente > ESCONDER_S) continue;
    for (const [d, l] of Object.entries(divs)) if (agora - l.ts > ESCONDER_S) delete divs[d];
  }
  return porCasa;
}

// Lugar da divisão na planta: o definido em PLANTAS ou um lugar automático
function lugar(no, div, i, total) {
  const fixo = PLANTAS[no] && PLANTAS[no][div];
  if (fixo) return fixo;
  if (total === 1) return [1, 1, 6, 2];                       // uma divisão ocupa a casa toda
  if (total === 2) return [1 + i * 3, 1, 3, 2];               // duas lado a lado
  return [1 + (i % 2) * 3, 1 + Math.floor(i / 2), 3, 1];      // três ou quatro: duas por andar
}

// RF40: lista das casas sem comunicação há mais de offline_s segundos
function listaSemComunicacao(porCasa) {
  const caixa = el('div', 'lista-sem');
  caixa.setAttribute('role', 'status');
  const semCom = [];

  for (const [no, divs] of Object.entries(porCasa)) {
    // 1) última leitura da casa (copia a ideia da 1.ª linha de desenharCasa)
    const ultima = Math.max(...Object.values(divs).map((l) => l.ts));

    // 2) atraso = pacote.agora menos essa última leitura
    const atraso = pacote.agora - ultima;

    // 3) se o atraso for maior que pacote.offline_s, guarda { no, atraso } em semCom
    if (atraso > pacote.offline_s) {
      semCom.push({ no, atraso });
    }
  }

  if (semCom.length === 0) {
    caixa.classList.add('ok');
    caixa.textContent = 'Todas as casas estão a comunicar.';
    return caixa;
  }

  // 4) acrescenta à caixa um título «Sem comunicação (N)» e uma lista <ul>
  //    com um <li> por casa: nomeCasa(no) + ', há ' + haQuanto(atraso)
  semCom.sort((a, b) => a.no.localeCompare(b.no, 'pt', { numeric: true }));

  caixa.append(el('strong', '', `Sem comunicação (${semCom.length})`));
  const lista = el('ul');
  for (const { no, atraso } of semCom) {
    lista.append(el('li', '', `${nomeCasa(no)}, há ${haQuanto(atraso)}`));
  }
  caixa.append(lista);

  return caixa;
}

// ---------- desenhar as casas ----------
// Cada casa é um desenho SVG: um triângulo (telhado), um retângulo (paredes)
// e um retângulo por divisão. A divisão fica mais amarela quanto mais forte o LED.
const CORES = ['#2563A8', '#0F7C8C', '#5048A8', '#2F5D86'];   // uma cor por casa
const LUZ = '#FFC94A';                                          // cor da luz acesa
const COLUNA = 340 / 6;                                         // largura de uma coluna (as paredes têm 340)
const ANDAR = 85;                                               // altura de um andar

// Bandeiras simplificadas, desenhadas com retângulos
const BANDEIRAS = {
  CH: '<svg viewBox="0 0 32 32" class="bandeira" aria-hidden="true"><rect width="32" height="32" fill="#D52B1E"/><rect x="13" y="6" width="6" height="20" fill="#fff"/><rect x="6" y="13" width="20" height="6" fill="#fff"/></svg>',
  PT: '<svg viewBox="0 0 30 20" class="bandeira" aria-hidden="true"><rect width="12" height="20" fill="#046A38"/><rect x="12" width="18" height="20" fill="#DA291C"/><circle cx="12" cy="10" r="4" fill="#FFE900"/></svg>',
};

// Cria um elemento SVG com os atributos indicados
function svg(tag, attrs) {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  return e;
}

function desenharCasa(no, divs, cor) {
  const ultima = Math.max(...Object.values(divs).map((l) => l.ts));
  const atraso = pacote.agora - ultima;
  const comunica = atraso <= pacote.offline_s;

  const casa = el('article', 'casa' + (comunica ? '' : ' sem-comunicacao'));
  casa.style.setProperty('--cor-casa', cor);

  // Desenho: telhado, chaminé e paredes
  const d = svg('svg', { viewBox: '0 0 400 300', class: 'desenho', role: 'group', 'aria-label': nomeCasa(no) });
  const traco = comunica ? '' : '10 7';                 // contorno tracejado quando não comunica
  d.append(svg('rect', { x: 285, y: 35, width: 30, height: 60, fill: cor }));
  d.append(svg('polygon', { points: '10,112 200,20 390,112', fill: cor }));
  d.append(svg('rect', { x: 30, y: 110, width: 340, height: 170, fill: '#fff', stroke: cor, 'stroke-width': 6, 'stroke-dasharray': traco }));

  // Divisões dentro das paredes
  const nomes = Object.keys(divs);
  nomes.forEach((div, i) => {
    const l = divs[div];
    const [col, lin, larg, alt] = lugar(no, div, i, nomes.length);
    const x = 30 + (col - 1) * COLUNA, y = 110 + (lin - 1) * ANDAR;
    const w = larg * COLUNA, h = alt * ANDAR;
    const parada = pacote.agora - l.ts > pacote.offline_s;
    const led = Number(l.led_pct) || 0;
    const pres = !parada && Number(l.presenca) === 1;
    const escolha = escolhida && escolhida.no === no && escolhida.div === div;

    const g = svg('g', {
      class: 'sala' + (escolha ? ' escolhida' : ''), tabindex: 0, role: 'button',
      'aria-label': `${nomeDiv(div)}: ${parada ? 'sem leituras' : `LED ${led} %, ${pres ? 'com presença' : 'vazia'}`}`
    });
    g.append(svg('rect', {
      x, y, width: w, height: h, fill: parada ? '#E3E9F0' : LUZ,
      'fill-opacity': parada ? 1 : led / 100, stroke: cor, 'stroke-width': escolha ? 7 : 3
    }));

    const nomeSala = svg('text', { x: x + 12, y: y + 30, class: 'sala-nome' });
    nomeSala.textContent = nomeDiv(div);
    g.append(nomeSala);
    if (pres) g.append(svg('circle', { cx: x + w - 18, cy: y + h / 2, r: 8, class: 'pessoa' }));   // ponto = alguém na divisão

    const info = svg('text', { x: x + 12, y: y + h - 14, class: 'sala-info' });
    info.textContent = parada ? 'sem leituras' : `LED ${led} %`;
    g.append(info);

    g.addEventListener('click', () => escolher(no, div));
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); escolher(no, div); } });
    d.append(g);
  });
  casa.append(d);

  // Rodapé do cartão: nome, número de divisões e estado da comunicação
  const n = nomes.length;
  const pe = el('div', 'casa-pe');
  const nome = el('div');
  nome.append(el('h3', '', nomeCasa(no)), el('p', 'casa-divs', `${n} ${n === 1 ? 'divisão' : 'divisões'}`));
  pe.append(nome, el('span', 'comunica ' + (comunica ? 'ok' : 'sem'),
    comunica ? 'A comunicar' : `Sem comunicação há ${haQuanto(atraso)}`));
  casa.append(pe);
  return casa;
}

// ---------- resumo no topo: três cartões ----------
function eMaquete(no) {
  return ((casas[no] || {}).descricao || '').toLowerCase() === 'maquete';
}

function desenharResumo(porCasa) {
  // A maquete não é uma casa: fica fora das contagens, como no relatório
  const ids = Object.keys(porCasa).filter((no) => !eMaquete(no));
  let aComunicar = 0, divTotal = 0, divAcesas = 0;
  const paises = new Set();
  for (const no of ids) {
    const divs = Object.values(porCasa[no]);
    const ultima = Math.max(...divs.map((l) => l.ts));
    if (pacote.agora - ultima <= pacote.offline_s) aComunicar++;
    for (const l of divs) {
      divTotal++;
      if (pacote.agora - l.ts <= pacote.offline_s && (Number(l.led_pct) || 0) > 0) divAcesas++;
    }
    paises.add((casas[no] || {}).pais || '?');
  }
  const semCom = ids.length - aComunicar;
  $('kpi-casas').innerHTML = `${aComunicar}<small> / ${ids.length}</small>`;
  $('kpi-casas-sub').textContent = semCom ? `${semCom} sem comunicação` : 'Todas a enviar leituras';
  $('kpi-luz').innerHTML = `${divAcesas}<small> / ${divTotal}</small>`;
  $('kpi-luz-sub').textContent = Object.keys(porCasa).some(eMaquete)
    ? 'Nas casas que estão a comunicar (sem a maquete)'
    : 'Nas casas que estão a comunicar';
  $('kpi-locais').textContent = paises.size;
  $('kpi-locais-sub').textContent = [...paises].map((p) => PAISES[p] || p).join(' e ');
}

// ---------- filtro por país: Todos, Portugal, Suíça ----------
function desenharFiltro(porCasa) {
  const paises = [...new Set(Object.keys(porCasa).map((no) => (casas[no] || {}).pais || '?'))]
    .sort((a, b) => (PAISES[a] || a).localeCompare(PAISES[b] || b, 'pt'));
  const caixa = $('filtro');
  caixa.replaceChildren();
  if (paises.length < 2) return;            // com um só país (ex.: um cliente), o filtro não faz falta
  for (const p of ['todos', ...paises]) {
    const b = el('button', 'filtro-botao', p === 'todos' ? 'Todas' : (PAISES[p] || p));
    b.type = 'button';
    b.setAttribute('aria-pressed', String(filtro === p));
    b.addEventListener('click', () => { filtro = p; desenharCasas(); });
    caixa.append(b);
  }
}

// Agrupa as casas por país; cada país tem o seu cabeçalho com a hora local
function desenharCasas() {
  const caixa = $('casas');
  caixa.replaceChildren();
  const porCasa = agrupar(pacote.leituras, pacote.agora);
  $('aviso-sem').replaceChildren(listaSemComunicacao(porCasa));
  desenharResumo(porCasa);
  desenharFiltro(porCasa);
  const ids = Object.keys(porCasa).sort((a, b) => a.localeCompare(b, 'pt', { numeric: true }));

  const porPais = {};
  ids.forEach((no, i) => {
    const pais = (casas[no] || {}).pais || '?';
    (porPais[pais] = porPais[pais] || []).push({ no, cor: CORES[i % CORES.length] });
  });

  for (const [pais, lista] of Object.entries(porPais)) {
    if (filtro !== 'todos' && filtro !== pais) continue;
    const grupo = el('section', 'pais');
    const cab = el('div', 'pais-cab');
    const titulo = el('h2');
    titulo.innerHTML = BANDEIRAS[pais] || '';
    titulo.append(PAISES[pais] || pais);
    cab.append(titulo);
    cab.append(el('span', 'pais-hora', 'hora local ' + horaLocal((casas[lista[0].no] || {}).fuso)));
    grupo.append(cab);

    const fila = el('div', 'fila-casas');
    for (const { no, cor } of lista) fila.append(desenharCasa(no, porCasa[no], cor));
    grupo.append(fila);
    caixa.append(grupo);
  }
}

// ---------- detalhe da divisão escolhida ----------
function desenharValores() {
  if (!escolhida) return;
  const l = pacote.leituras.find((x) => x.no_id === escolhida.no && x.divisao === escolhida.div);
  if (!l) return;
  const info = casas[escolhida.no] || {};
  $('det-casa').textContent = `${nomeCasa(escolhida.no)} · ${PAISES[info.pais] || info.pais || ''}`;
  $('det-titulo').textContent = nomeDiv(escolhida.div);

  const linhas = [
    ['Presença', Number(l.presenca) === 1 ? 'sim' : 'não'],
    ['LED', `${Number(l.led_pct) || 0} %`],
    ['Modo', l.modo === 'auto' ? 'automático' : (l.modo || '')],
    ['Luz ambiente', textoLuz(l)],
    ['Última leitura', `${horaLocal(info.fuso, l.ts)} (há ${haQuanto(pacote.agora - l.ts)})`],
  ];
  if (l.corrente_ma !== null && l.corrente_ma !== undefined) linhas.splice(2, 0, ['Corrente', `${l.corrente_ma} mA`]);

  const dl = $('det-valores');
  dl.replaceChildren();
  for (const [t, v] of linhas) { dl.append(el('dt', '', t)); dl.append(el('dd', '', v)); }
}

// Consumo de hoje (desde a meia-noite na hora local da casa), em mWh.
// A poupança compara com a luz a 100 % apenas durante o tempo em que esteve acesa (RF26).
// Cada leitura conta durante o tempo até à leitura seguinte, no máximo 60 s,
// para uma falha de comunicação não contar como luz acesa.
function consumoHoje(leituras, no, fuso) {
  const agora = Math.floor(Date.now() / 1000);
  const p = new Intl.DateTimeFormat('en-GB', { timeZone: fuso || 'Europe/Lisbon', hour: 'numeric', minute: 'numeric', second: 'numeric', hourCycle: 'h23' })
    .formatToParts(new Date()).reduce((o, x) => ({ ...o, [x.type]: Number(x.value) }), {});
  const meiaNoite = agora - (p.hour * 3600 + p.minute * 60 + p.second);

  let mWh = 0, mWh100 = 0;
  for (let i = 0; i < leituras.length - 1; i++) {
    const l = leituras[i];
    if (l.ts < meiaNoite) continue;
    const dt = Math.min(leituras[i + 1].ts - l.ts, 60);
    const mW = (no === 'no1' && l.corrente_ma !== null)
      ? 3.3 * Number(l.corrente_ma)                       // nó 1: corrente medida pelo INA219
      : P_100_MW * (Number(l.led_pct) || 0) / 100;         // restantes: estimado pela intensidade
    mWh += mW * dt / 3600;
    if ((Number(l.led_pct) || 0) > 0) {
      mWh100 += P_100_MW * dt / 3600;                      // só o tempo em que a luz esteve acesa, a 100 %
    }
  }
  return { mWh, poupanca: mWh100 - mWh, mWh100 };
}

// Gráfico das últimas 24 h: LED (%), luz ambiente e presença
// O histórico do servidor não traz o tipo de sensor em cada leitura: vem da última leitura ou da lista dos nós
function desenharGrafico(leituras, fuso, no, div) {
  const atual = pacote.leituras.find((x) => x.no_id === no && x.divisao === div) || {};
  const sensor = (leituras.find((l) => l.sensor_luz) || {}).sensor_luz || atual.sensor_luz || (casas[no] || {}).sensor_luz || null;
  const luz = leituras.map((l) => {
    if (l.luz_raw === null || l.luz_raw === undefined) return null;
    if (sensor === 'digital') return Number(l.luz_raw) === 1 ? 0 : 100;     // escuro = 0, claro = 100
    if (sensor === 'lux') return Number(l.luz_raw);
    return Math.round(Number(l.luz_raw) / 4095 * 100);
  });
  const dados = {
    labels: leituras.map((l) => horaLocal(fuso, l.ts)),
    datasets: [
      {
        label: 'Presença', data: leituras.map((l) => Number(l.presenca) === 1 ? 100 : 0), stepped: true, fill: true,
        backgroundColor: 'rgba(16, 35, 61, 0.10)', borderWidth: 0, pointRadius: 0
      },
      {
        label: 'LED (%)', data: leituras.map((l) => Number(l.led_pct) || 0), stepped: true,
        borderColor: '#E0A100', backgroundColor: '#E0A100', borderWidth: 2, pointRadius: 0
      },
      {
        label: sensor === 'lux' ? 'Luz ambiente (lx)' : 'Luz ambiente (%)', data: luz, yAxisID: sensor === 'lux' ? 'lux' : 'y',
        borderColor: '#2563A8', backgroundColor: '#2563A8', borderWidth: 2, pointRadius: 0, tension: 0.2
      },
    ],
  };
  const escalas = {
    y: { min: 0, max: 100, ticks: { stepSize: 50 } },
    x: { ticks: { maxTicksLimit: 6, maxRotation: 0 } },
  };
  if (sensor === 'lux') escalas.lux = { position: 'right', min: 0, grid: { display: false } };

  if (grafico) grafico.destroy();
  grafico = new Chart($('grafico'), {
    type: 'line',
    data: dados,
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'index', intersect: false },
      scales: escalas,
      plugins: { legend: { labels: { boxWidth: 12, font: { family: 'Atkinson Hyperlegible' } } } },
    },
  });
}

// ---------- previsão da IA para amanhã ----------
// Formato do contrato de previsões (ai/docs/contrato_previsoes.md): energia em Wh, um intervalo por hora.
// Só se mostra o total do dia quando todas as horas têm previsão, como pede o contrato.
const NOMES_METODO = {
  baseline_historico: 'referência histórica',
  regressao_linear: 'regressão linear',
  random_forest_regressor: 'Random Forest',
};

async function desenharPrevisao(no, div) {
  const resumo = $('prev-resumo'), caixa = $('prev-caixa-grafico'), origem = $('prev-origem');
  resumo.textContent = 'A carregar…';
  caixa.hidden = true;
  origem.textContent = '';
  let p;
  try {
    p = await pedir({ o: 'previsao', no_id: no, divisao: div });
  } catch (e) {
    resumo.textContent = 'Não foi possível obter a previsão.';
    return;
  }
  if (!escolhida || escolhida.no !== no || escolhida.div !== div) return;   // entretanto escolheu outra divisão
  if (p.sem_previsao || !Array.isArray(p.intervalos) || !p.intervalos.length) {
    resumo.textContent = 'Ainda não há previsão para esta divisão. A IA publica a previsão do dia seguinte às 20h.';
    return;
  }

  // O dia da previsão tem de ser amanhã no fuso do nó. Se a emissão de hoje falhou,
  // o servidor pode devolver a última que tem, e essa não pode aparecer como sendo para amanhã.
  const fuso = (casas[no] || {}).fuso || p.fuso;
  const agora = (pacote && pacote.agora) || Date.now() / 1000;
  const hoje = dataLocal(fuso, agora);
  const amanha = diaSeguinte(hoje);
  const antesDas20 = Number(horaLocal(fuso, agora).slice(0, 2)) < 20;   // a IA publica a previsão às 20h
  const alvo = /^\d{4}-\d{2}-\d{2}$/.test(p.data_alvo_local || '') ? p.data_alvo_local : null;
  if (alvo !== amanha) {
    resumo.textContent = !alvo
      ? 'A previsão recebida não diz para que dia é, por isso não é mostrada.'
      : alvo === hoje && antesDas20
        ? `A previsão para amanhã (${diaMes(amanha)}) sai às 20h. Até lá só existe a de hoje.`
        : alvo < amanha
          ? `Ainda não há previsão para amanhã (${diaMes(amanha)}). A mais recente é para ${diaMes(alvo)}: a emissão de hoje pode ter falhado.`
          : `A previsão recebida é para ${diaMes(alvo)} e não para amanhã (${diaMes(amanha)}), por isso não é mostrada.`;
    return;
  }

  const fator = p.unidade_energia === 'Wh' ? 1000 : 1;                   // mostramos em mWh, como o consumo de hoje
  const horas = p.intervalos.map((i) => horaLocal(fuso, Date.parse(i.inicio_hora_alvo_utc) / 1000));
  const valores = p.intervalos.map((i) => i.estado_previsao === 'disponivel' && i.energia_prevista !== null
    ? Number(i.energia_prevista) * fator : null);
  const faltam = valores.filter((v) => v === null).length;

  resumo.innerHTML = '';
  if (faltam === 0) {
    const total = valores.reduce((a, v) => a + v, 0);
    const pico = valores.indexOf(Math.max(...valores));
    resumo.append(el('strong', '', energia(total)),
      el('span', '', `previstos para amanhã, ${diaMes(amanha)}. Mais consumo por volta das ${horas[pico]}.`));
  } else {
    resumo.append(el('span', '', `Previsão incompleta: ${faltam} de ${valores.length} horas sem previsão, por isso não se mostra o total do dia.`));
  }

  caixa.hidden = false;
  if (graficoPrev) graficoPrev.destroy();
  // Barras e eixo na mesma unidade, sempre escrita no eixo e na dica (mWh, ou Wh se alguma hora passar de 1000 mWh)
  const emWh = Math.max(...valores.filter((v) => v !== null)) >= 1000;
  const unidade = emWh ? 'Wh' : 'mWh';
  const barras = valores.map((v) => v === null ? null : emWh ? v / 1000 : v);
  graficoPrev = new Chart($('grafico-prev'), {
    type: 'bar',
    data: { labels: horas, datasets: [{ label: `Previsto (${unidade})`, data: barras, backgroundColor: '#1F8A84', borderRadius: 3 }] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      scales: {
        x: { ticks: { maxTicksLimit: 6, maxRotation: 0 } },
        y: { beginAtZero: true, title: { display: true, text: `${unidade} por hora` } },
      },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => c.raw === null ? 'sem previsão' : `${c.raw.toFixed(emWh ? 3 : 1)} ${unidade}` } },
      },
    },
  });

  const emitida = p.emissao_utc ? horaLocal(fuso, Date.parse(p.emissao_utc) / 1000) : '';
  const metodo = NOMES_METODO[(p.modelo || {}).metodo] || (p.modelo || {}).metodo || '';
  origem.textContent = [metodo && `Modelo: ${metodo}`, emitida && `emitida às ${emitida}`, p.exemplo && p.exemplo.ficticio ? 'dados de exemplo' : '']
    .filter(Boolean).join(' · ');
}

async function escolher(no, div) {
  escolhida = { no, div };
  $('det-vazio').hidden = true;
  $('det-conteudo').hidden = false;
  desenharCasas();
  desenharValores();
  if (window.innerWidth <= 900) $('detalhe').scrollIntoView({ behavior: 'smooth' });

  $('det-consumo').textContent = 'A calcular…';
  desenharPrevisao(no, div);
  try {
    const fuso = (casas[no] || {}).fuso;
    const h = await pedir({ o: 'historico', no_id: no, divisao: div });
    const leituras = (h.leituras || []).sort((a, b) => a.ts - b.ts);
    desenharGrafico(leituras, fuso, no, div);

    const c = consumoHoje(leituras, no, fuso);
    const pct = c.mWh100 > 0 ? Math.round(c.poupanca / c.mWh100 * 100) : 0;
    $('det-consumo').innerHTML = '';
    $('det-consumo').append(el('strong', '', energia(c.mWh)),
      el('span', '', c.mWh100 > 0
        ? `Consumidos hoje. No tempo em que a luz esteve acesa, a 100 % seriam ${c.mWh100.toFixed(1)} mWh: poupança de ${c.poupanca.toFixed(1)} mWh (${pct} %).`
        : 'Consumidos hoje. A luz ainda não acendeu, por isso não há poupança a calcular.'));
  } catch (e) {
    $('det-consumo').textContent = 'Não foi possível obter o histórico.';
  }
}

// ---------- ciclo de atualização ----------
async function atualizar() {
  const estado = $('estado-pagina');
  try {
    pacote = await pedir({ o: 'estado' });
    desenharCasas();
    desenharValores();
    estado.className = 'estado-pagina';
    estado.textContent = 'Atualizado às ' + new Date().toLocaleTimeString('pt-PT');
  } catch (e) {
    estado.className = 'estado-pagina erro';
    estado.textContent = 'Sem ligação ao servidor';
  }
}

async function iniciar() {
  const hoje = new Date().toLocaleDateString('pt-PT', { weekday: 'long', day: 'numeric', month: 'long' });
  $('data-hoje').textContent = hoje.charAt(0).toUpperCase() + hoje.slice(1);
  try {
    const r = await pedir({ o: 'nos' });
    for (const n of r.nos || []) casas[n.no_id] = { pais: n.pais, fuso: n.fuso, descricao: n.descricao, sensor_luz: n.sensor_luz };
  } catch (e) { /* sem país e fuso, o painel funciona na mesma com a hora de Lisboa */ }
  await atualizar();
  setInterval(atualizar, INTERVALO_MS);
}

iniciar();
