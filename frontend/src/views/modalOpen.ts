import { createContext, useContext } from 'react'

export const ModalOpenContext = createContext(true)

export function useModalOpen() {
  return useContext(ModalOpenContext)
}
