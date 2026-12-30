import { Link } from 'react-router-dom'
import { moeda } from '../../utils/formatters.js'

export default function CaixaHeader({
  usuario,
  saldoGaveta,
  onAbrirMovimentacao,
  onAbrirFechamento,
  onLogout,
}) {
  return (
    <header className="pos-header">
      <div className="pos-brand">
        <span className="pos-logo-icon">🌿</span>
        <div>
          <h1>HORTIFRUTI</h1>
          <small>Caixa de {usuario?.nome || 'Operador'}</small>
        </div>
      </div>

      <div className="pos-drawer-badge" title="Dinheiro disponível na gaveta agora">
        <span>💵 Gaveta:</span>
        <strong>{moeda.format(saldoGaveta || 0)}</strong>
      </div>

      <div className="pos-header-actions">
        <Link className="button ghost sm" to="/pesagem" title="Pesar e etiquetar produtos">
          ⚖️ Pesar
        </Link>

        <button
          type="button"
          className="button ghost sm"
          onClick={onAbrirMovimentacao}
          title="Retirada para cofre ou entrada de troco"
        >
          💵 Sangria / Suprimento
        </button>

        <button
          type="button"
          className="button secondary sm"
          onClick={onAbrirFechamento}
          title="Conferir gaveta e fechar o caixa do dia"
        >
          🔒 Fechar Caixa
        </button>
      </div>

      <div className="pos-user-area">
        <div className="pos-operator-info">
          <span className="operator-role">{usuario?.perfil === 'GERENTE' ? '👑 Gerente' : '🛒 Operador'}</span>
          <strong>{usuario?.nome || 'Operador'}</strong>
        </div>
        <button className="button ghost sm" onClick={onLogout} title="Sair do sistema">
          Sair
        </button>
      </div>
    </header>
  )
}
