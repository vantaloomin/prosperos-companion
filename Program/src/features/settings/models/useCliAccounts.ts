import { useQuery } from '@tanstack/react-query'
import { api } from '../../../api'
import type { CliAccount } from './cliAccounts'

export const CLI_ACCOUNTS_KEY = ['cli-accounts']
export interface FoundAccounts { enabled: boolean; accounts: CliAccount[] }

/** The Claude Code and Codex accounts on this computer. Each account's sign-in is asked of its CLI, which takes a
 * moment, so the list is kept a while. */
export const useCliAccounts = () => useQuery({ queryKey: CLI_ACCOUNTS_KEY, queryFn: () => api<FoundAccounts>('/models/cli-accounts'), staleTime: 5 * 60_000 })
