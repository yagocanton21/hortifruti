import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import JsBarcode from 'jsbarcode'

const moeda = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })
const peso = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})

// "2026-12-31" -> "31/12/2026", sem conversão de fuso.
const dataCurta = (iso) => iso.split('-').reverse().join('/')

function EtiquetaPesagem({ pesagem, loja }) {
  const codigoBarras = useRef(null)
  const { codigo_barras: ean } = pesagem

  useEffect(() => {
    if (!codigoBarras.current || !ean) return
    JsBarcode(codigoBarras.current, ean, {
      format: 'EAN13',
      width: 2,
      height: 50,
      fontSize: 16,
      margin: 10,
      background: '#ffffff',
      lineColor: '#000000',
    })
  }, [ean])

  const tara = Math.round(Number(pesagem.tara_kg) * 1000)

  return (
    <section className="label-preview-section">
      {/* Tamanho de página só enquanto a etiqueta está na tela, para não afetar o cupom. */}
      <style>{'@media print { @page { size: 60mm 60mm; margin: 0; } }'}</style>
      <div className="label-preview-heading">
        <div>
          <span className="eyebrow">ETIQUETA</span>
          <h2>Prévia da etiqueta</h2>
          {!loja && (
            <p>
              Falta o nome e o CNPJ da loja: <Link to="/configuracoes">preencher em Configurações</Link>.
            </p>
          )}
          {!ean && (
            <p>
              Sem código de barras: o código interno do produto precisa ter somente números, com até
              4 dígitos.
            </p>
          )}
        </div>
        <div className="preview-actions">
          <span className="preview-badge">60 × 60 mm · EAN-13</span>
          <button className="button primary" type="button" onClick={() => window.print()}>
            Imprimir etiqueta
          </button>
        </div>
      </div>

      <div className="produce-label" aria-label="Etiqueta de pesagem">
        <header>
          <strong>{loja?.nome ?? 'HORTIFRUTI'}</strong>
          {loja?.cnpj && <span>CNPJ {loja.cnpj}</span>}
          {loja?.endereco && <span>{loja.endereco}</span>}
        </header>
        <div className="label-product">{pesagem.produto_nome}</div>
        <div className="label-values">
          <div><span>Peso líquido</span><strong>{peso.format(Number(pesagem.peso_kg))} kg</strong></div>
          <div><span>Preço/kg</span><strong>{moeda.format(Number(pesagem.preco_kg))}</strong></div>
          <div className="label-total"><span>Total</span><strong>{moeda.format(Number(pesagem.total))}</strong></div>
        </div>
        <div className="label-info">
          <span>Embalado em {new Date(pesagem.criado_em).toLocaleDateString('pt-BR')}</span>
          {pesagem.validade && <strong>Validade {dataCurta(pesagem.validade)}</strong>}
          {tara > 0 && <span>Tara {tara} g</span>}
          {pesagem.lote && <span>Lote {pesagem.lote}</span>}
          {pesagem.origem && <span>Origem: {pesagem.origem}</span>}
          {pesagem.conservacao && <span>{pesagem.conservacao}</span>}
        </div>
        {ean && (
          <div className="barcode-area">
            <svg ref={codigoBarras} role="img" aria-label={`Código de barras ${ean}`} />
          </div>
        )}
      </div>
    </section>
  )
}

export default EtiquetaPesagem
