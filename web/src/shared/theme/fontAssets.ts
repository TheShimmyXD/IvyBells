/** Las fuentes van siempre como archivo: la CSP de Tauri (font-src 'self') bloquea las
 * incrustadas en data:, y la de iconos pesa menos que el limite de 4 KB de Vite. */
export function inlineAsset(filePath: string): boolean | undefined {
  return /\.(woff2?|ttf|otf)$/i.test(filePath) ? false : undefined;
}
