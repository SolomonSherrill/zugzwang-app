/** WEB-1b C1: the types of libraryWait.mjs (the core worker's wait for the library), for the tests that import it */
export declare const WAIT: { firstMs: number; maxStepMs: number; boundMs: number }
export declare function isHeld(e: unknown): boolean
export interface PoolWaitOptions {
  now?: () => number
  sleep?: (ms: number) => Promise<void>
  onWait?: (w: { tries: number; waitedMs: number; error: string }) => void
  boundMs?: number
  firstMs?: number
  maxStepMs?: number
}
export declare function waitForPool<T>(open: (tries: number) => Promise<T>, opts?: PoolWaitOptions): Promise<{ value: T; tries: number; waitedMs: number }>
