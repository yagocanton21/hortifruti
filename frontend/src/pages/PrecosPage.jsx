import { useEffect, useState } from 'react'
import { alterarPrecosEmLote, listarProdutos, listarPromocoes } from '../services/api.js'
import { moeda } from '../utils/formatters.js'

// Aceita "6,99" ou "6.99". Retorna null se não for um preço válido.
function lerPreco(texto) {
  const limpo = texto.trim().replace(',', '.')
  if (!/^\d+(\.\d{1,2})?$/.test(limpo)) return null
  return Number(limpo) > 0 ? Number(limpo) : null
}

const paraCampo = (valor) => valor.toFixed(2).replace('.', ',')

async function buscarDados() {
  const [produtos, promocoes] = await Promise.all([
    listarProdutos({ ativo: 'true' }),
    listarPromocoes({ apenasAtivas: true }),
  ])
  return { produtos, promocoes }
}

export default function PrecosPage() {
  const [produtos, setProdutos] = useState([])
  const [emOferta, setEmOferta] = useState(new Set())
  const [novos, setNovos] = useState({}) // id -> texto digitado
  const [busca, setBusca] = useState('')
  const [unidade, setUnidade] = useState('')
  const [percentual, setPercentual] = useState('')
  const [erro, setErro] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [salvando, setSalvando] = useState(false)

  function aplicarDados({ produtos: lista, promocoes }) {
    setProdutos(lista)
    setEmOferta(new Set(promocoes.map((p) => p.produto_id)))
  }

  useEffect(() => {
    buscarDados().then(aplicarDados).catch((e) => setErro(e.message))
  }, [])

  const visiveis = produtos.filter((p) => {
    if (unidade && p.unidade_venda !== unidade) return false
    const termo = busca.trim().toLowerCase()
    return !termo || p.nome.toLowerCase().includes(termo) || p.codigo_interno.toLowerCase().includes(termo)
  })

  const preenchidos = produtos.filter((p) => (novos[p.id] ?? '').trim() !== '')
  const invalidos = preenchidos.filter((p) => lerPreco(novos[p.id]) === null)
  const alteracoes = preenchidos
    .map((p) => ({ produto: p, atual: Number(p.preco_atual), novo: lerPreco(novos[p.id]) }))
    .filter((a) => a.novo !== null && a.novo !== a.atual)

  // Alerta de provável erro de digitação (ex: 69,9 no lugar de 6,99).
  const suspeito = (atual, novo) => atual > 0 && (novo > atual * 1.5 || novo < atual * 0.5)

  useEffect(() => {
    if (alteracoes.length === 0) return undefined
    const avisar = (e) => e.preventDefault()
    window.addEventListener('beforeunload', avisar)
    return () => window.removeEventListener('beforeunload', avisar)
  }, [alteracoes.length])

  function aplicarPercentual(event) {
    event.preventDefault()
    const p = Number(percentual.trim().replace(',', '.'))
    if (!p || p <= -100) {
      setErro('Informe um percentual, ex: 10 para aumentar ou -5 para baixar.')
      return
    }
    setErro('')
    setNovos((atual) => {
      const copia = { ...atual }
      // Sempre sobre o preço atual, para não acumular se aplicar duas vezes.
      for (const produto of visiveis) {
        const centavos = Math.round(Math.round(Number(produto.preco_atual) * 100) * (1 + p / 100))
        if (centavos > 0) copia[produto.id] = paraCampo(centavos / 100)
      }
      return copia
    })
  }

  // Enter pula para o próximo preço.
  function aoTeclar(event) {
    if (event.key !== 'Enter') return
    event.preventDefault()
    const campos = [...document.querySelectorAll('input[data-preco]')]
    campos[campos.indexOf(event.target) + 1]?.focus()
  }

  async function salvar() {
    const resumo = alteracoes.slice(0, 15).map(
      (a) => `${suspeito(a.atual, a.novo) ? '⚠️ ' : ''}${a.produto.nome}: ${moeda.format(a.atual)} → ${moeda.format(a.novo)}`,
    )
    if (alteracoes.length > 15) resumo.push(`... e mais ${alteracoes.length - 15}`)
    const grandes = alteracoes.filter((a) => suspeito(a.atual, a.novo)).length
    const aviso = grandes ? `\n\n⚠️ ${grandes} preço(s) mudando mais de 50%. Confira.` : ''
    if (!window.confirm(`Alterar ${alteracoes.length} preço(s)?\n\n${resumo.join('\n')}${aviso}`)) return

    setSalvando(true)
    setErro('')
    setMensagem('')
    try {
      const { alterados } = await alterarPrecosEmLote(
        alteracoes.map((a) => ({
          produto_id: a.produto.id,
          preco_anterior: a.produto.preco_atual,
          preco_novo: a.novo.toFixed(2),
        })),
      )
      setNovos({})
      setMensagem(`${alterados} preço(s) atualizado(s).`)
      aplicarDados(await buscarDados())
    } catch (e) {
      setErro(e.message)
      // Mantém o que foi digitado e traz os preços atuais.
      if (e.status === 409) aplicarDados(await buscarDados())
    } finally {
      setSalvando(false)
    }
  }

  return (
    <main className="content">
      <div className="page-heading">
        <div>
          <span className="eyebrow">OPERAÇÃO</span>
          <h1>Preços do Dia</h1>
          <p>Digite só os preços que mudaram. Enter pula para o próximo.</p>
        </div>
      </div>

      {erro && <div className="alert error" role="alert">{erro}</div>}
      {mensagem && <p role="status">✅ {mensagem}</p>}

      <section className="panel">
        <div className="price-toolbar">
          <label className="price-search">
            <span>Buscar</span>
            <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Nome ou código" />
          </label>
          <label>
            <span>Venda por</span>
            <select value={unidade} onChange={(e) => setUnidade(e.target.value)}>
              <option value="">Todos</option>
              <option value="KG">Quilo</option>
              <option value="UN">Unidade</option>
            </select>
          </label>
          <form onSubmit={aplicarPercentual}>
            <label>
              <span>Reajuste (%) nos {visiveis.length} da lista</span>
              <input value={percentual} onChange={(e) => setPercentual(e.target.value)} placeholder="Ex: 10 ou -5" />
            </label>
            <button className="button secondary" type="submit">Aplicar</button>
          </form>
        </div>

        <div className="table-scroll">
          <table className="price-table">
            <thead>
              <tr><th>Código</th><th>Produto</th><th>Preço atual</th><th>Preço novo</th><th>Variação</th></tr>
            </thead>
            <tbody>
              {visiveis.map((p) => {
                const atual = Number(p.preco_atual)
                const texto = novos[p.id] ?? ''
                const novo = lerPreco(texto)
                const variacao = novo !== null && atual > 0 ? (novo / atual - 1) * 100 : null
                return (
                  <tr key={p.id}>
                    <td>{p.codigo_interno}</td>
                    <td>
                      {p.nome} <small>/{p.unidade_venda}</small>
                      {emOferta.has(p.id) && (
                        <small className="price-offer" title="Enquanto a oferta valer, o caixa cobra o preço dela">
                          🔥 em oferta
                        </small>
                      )}
                    </td>
                    <td>{moeda.format(atual)}</td>
                    <td>
                      <input
                        data-preco
                        inputMode="decimal"
                        aria-label={`Preço novo de ${p.nome}`}
                        aria-invalid={texto.trim() !== '' && novo === null}
                        value={texto}
                        placeholder={paraCampo(atual)}
                        onChange={(e) => setNovos({ ...novos, [p.id]: e.target.value })}
                        onKeyDown={aoTeclar}
                      />
                    </td>
                    <td className={variacao && suspeito(atual, novo) ? 'price-warning' : ''}>
                      {variacao ? `${variacao > 0 ? '+' : ''}${variacao.toFixed(1).replace('.', ',')}%` : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {visiveis.length === 0 && <p>Nenhum produto encontrado.</p>}
        </div>

        <div className="price-footer">
          <span>
            {alteracoes.length} preço(s) a alterar
            {invalidos.length > 0 && ` · ${invalidos.length} valor(es) inválido(s)`}
          </span>
          <button
            className="button ghost"
            type="button"
            disabled={preenchidos.length === 0 || salvando}
            onClick={() => setNovos({})}
          >
            Limpar
          </button>
          <button
            className="button primary"
            type="button"
            disabled={alteracoes.length === 0 || invalidos.length > 0 || salvando}
            onClick={salvar}
          >
            {salvando ? 'Salvando...' : 'Salvar preços'}
          </button>
        </div>
      </section>
    </main>
  )
}
