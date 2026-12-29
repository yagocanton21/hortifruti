export const moeda = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
})

export const pesoFmt = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})

export const dataHoraFormat = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
})

export const dataFormat = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
})

// Mesmo arredondamento do servidor (meio centavo para cima), sem erro de ponto flutuante.
export function calcularSubtotal(quantidade, preco) {
  return Math.round((Math.round(quantidade * 1000) * Math.round(preco * 100)) / 1000) / 100
}
