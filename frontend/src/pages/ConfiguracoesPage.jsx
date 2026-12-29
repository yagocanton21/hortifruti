import { useEffect, useState } from 'react'
import {
  criarEmbalagem,
  excluirEmbalagem,
  listarEmbalagens,
  obterLoja,
  salvarLoja,
} from '../services/api.js'

export default function ConfiguracoesPage() {
  const [loja, setLoja] = useState({ nome: '', cnpj: '', endereco: '' })
  const [embalagens, setEmbalagens] = useState([])
  const [nova, setNova] = useState({ nome: '', gramas: '' })
  const [mensagem, setMensagem] = useState('')
  const [erro, setErro] = useState('')

  useEffect(() => {
    Promise.all([obterLoja(), listarEmbalagens()])
      .then(([dados, lista]) => {
        if (dados) setLoja(dados)
        setEmbalagens(lista)
      })
      .catch((e) => setErro(e.message))
  }, [])

  async function executar(acao, sucesso) {
    setErro('')
    setMensagem('')
    try {
      await acao()
      setMensagem(sucesso)
    } catch (e) {
      setErro(e.message)
    }
  }

  function enviarLoja(event) {
    event.preventDefault()
    executar(async () => setLoja(await salvarLoja(loja)), 'Dados da loja salvos.')
  }

  function enviarEmbalagem(event) {
    event.preventDefault()
    executar(async () => {
      await criarEmbalagem({ nome: nova.nome, tara_kg: (Number(nova.gramas) / 1000).toFixed(3) })
      setNova({ nome: '', gramas: '' })
      setEmbalagens(await listarEmbalagens())
    }, 'Embalagem cadastrada.')
  }

  function remover(embalagem) {
    if (!window.confirm(`Excluir a embalagem "${embalagem.nome}"?`)) return
    executar(async () => {
      await excluirEmbalagem(embalagem.id)
      setEmbalagens(await listarEmbalagens())
    }, 'Embalagem excluída.')
  }

  const campoLoja = (campo) => ({
    value: loja[campo],
    onChange: (e) => setLoja({ ...loja, [campo]: e.target.value }),
  })

  return (
    <main className="content narrow">
      <div className="page-heading">
        <div>
          <span className="eyebrow">SISTEMA</span>
          <h1>Configurações</h1>
          <p>Dados que saem na etiqueta dos produtos pesados.</p>
        </div>
      </div>

      {erro && <div className="alert error" role="alert">{erro}</div>}
      {mensagem && <p role="status">✅ {mensagem}</p>}

      <form className="panel" onSubmit={enviarLoja}>
        <h2>Dados da loja</h2>
        <div className="form-grid">
          <label>
            <span>Nome da loja *</span>
            <input required minLength={2} maxLength={60} {...campoLoja('nome')} />
          </label>
          <label>
            <span>CNPJ</span>
            <input maxLength={20} {...campoLoja('cnpj')} />
          </label>
          <label className="wide">
            <span>Endereço</span>
            <input maxLength={100} {...campoLoja('endereco')} />
          </label>
        </div>
        <button className="button primary" type="submit">Salvar</button>
      </form>

      <section className="panel" style={{ marginTop: 24 }}>
        <h2>Embalagens e tara</h2>
        <p>Pese cada embalagem vazia na balança e cadastre o peso em gramas.</p>
        <form className="form-grid" onSubmit={enviarEmbalagem}>
          <label>
            <span>Nome</span>
            <input
              required
              minLength={2}
              maxLength={60}
              placeholder="Ex: Bandeja média"
              value={nova.nome}
              onChange={(e) => setNova({ ...nova, nome: e.target.value })}
            />
          </label>
          <label>
            <span>Peso vazio (g)</span>
            <input
              required
              type="number"
              min="1"
              step="1"
              value={nova.gramas}
              onChange={(e) => setNova({ ...nova, gramas: e.target.value })}
            />
          </label>
          <button className="button primary" type="submit">Adicionar</button>
        </form>
        <table style={{ width: '100%', marginTop: 16 }}>
          <tbody>
            {embalagens.map((e) => (
              <tr key={e.id}>
                <td>{e.nome}</td>
                <td>{Math.round(Number(e.tara_kg) * 1000)} g</td>
                <td style={{ textAlign: 'right' }}>
                  <button className="button ghost sm" type="button" onClick={() => remover(e)}>
                    Excluir
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  )
}
