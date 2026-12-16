import type { GroupMember } from './api'

// A mídia da cópia ou da referência é quem dá nome à URL: um item da Entrada pelo id, um arquivo
// da Biblioteca pelo caminho. A mesma URL serve sempre a mesma mídia, em qualquer busca.
function mediaUrl(member: GroupMember, kind: 'thumbnail' | 'preview') {
  if (member.item_id !== null) return `/api/inventory/items/${member.item_id}/${kind}`
  return `/api/duplicates/library/${kind}?path=${encodeURIComponent(member.path)}`
}

export const thumbnailUrl = (member: GroupMember) => mediaUrl(member, 'thumbnail')
export const previewUrl = (member: GroupMember) => mediaUrl(member, 'preview')
