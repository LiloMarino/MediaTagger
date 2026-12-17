// O último pedaço do caminho, com a barra do Windows ou a do Linux.
export function baseName(path: string) {
  return path.split(/[\\/]/).at(-1) ?? path
}
