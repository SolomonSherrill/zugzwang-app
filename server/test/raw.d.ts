// STATS-1: the owner's query (scripts/installs.sql) read as text by the test that runs it (Vite's ?raw)
declare module '*.sql?raw' {
  const text: string
  export default text
}
