import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { evaluate } from './api.js'
import { deleteItem, finishLogin, getConfig, itemId, listItems, saveItem, signedIn } from './account.js'

/** 계정 기능이 설정된 주소인지와 로그인 여부 */
export function useAccount() {
  return useQuery({ queryKey: ['account'], staleTime: Infinity, queryFn: async () => {
    const config = await getConfig()
    if (config) await finishLogin(config)
    return { config, user: !!config && signedIn() }
  } }).data
}

/** 같은 조건은 한 번만 계산한다. 지도의 요약창과 결과 화면이 함께 쓴다 */
export const useEvaluation = (request) =>
  useQuery({ queryKey: ['evaluate', request], queryFn: () => evaluate(request), enabled: !!request,
    staleTime: 5 * 60_000, retry: false })

export const useSaved = (enabled) => useQuery({ queryKey: ['saved'], queryFn: listItems, enabled, retry: false })

export async function toItem(kind, { industry, address, lat, lon }, label, grade) {
  const place = address ? { address } : { lat, lon }
  return { kind, id: await itemId(industry, place), industry, place, label: address ?? label ?? '', grade, memo: '' }
}

const same = (a, b) => a.kind === b.kind && a.id === b.id

/** 저장과 삭제는 서버 응답을 기다리지 않고 먼저 화면에 반영하고, 실패하면 되돌린다 (낙관적 업데이트) */
export function useSaveMutations() {
  const client = useQueryClient()
  const optimistic = (change) => ({
    onMutate: async (item) => {
      await client.cancelQueries({ queryKey: ['saved'] })
      const before = client.getQueryData(['saved'])
      client.setQueryData(['saved'], (list) => list && change(list, item))
      return { before }
    },
    onError: (_e, _item, context) => client.setQueryData(['saved'], context?.before),
    onSettled: () => client.invalidateQueries({ queryKey: ['saved'] }),
  })
  const save = useMutation({ mutationFn: saveItem, ...optimistic((list, item) =>
    [{ at: Math.floor(Date.now() / 1000), ...item }, ...list.filter((i) => !same(i, item))]) })
  const remove = useMutation({ mutationFn: deleteItem, ...optimistic((list, item) => list.filter((i) => !same(i, item))) })
  return { save, remove }
}
