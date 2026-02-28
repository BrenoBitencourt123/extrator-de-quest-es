export type LocalPageImageMap = Record<string, Record<number, string>>;

export const localPageImageMap: LocalPageImageMap = {
  'enem-2020-dia2': {
    3: 'outputs/enem_2020_dia_2/images/questao 93.png',
    5: 'outputs/enem_2020_dia_2/images/questao 99.png',
    9: 'outputs/enem_2020_dia_2/images/questao 113.png',
    16: 'outputs/enem_2020_dia_2/images/questao 136.png',
    23: 'outputs/enem_2020_dia_2/images/questao 160.png',
    25: 'outputs/enem_2020_dia_2/images/questao 166.png',
    29: 'outputs/enem_2020_dia_2/images/questao 175.png',
    30: 'outputs/enem_2020_dia_2/images/questao 176.png',
    31: 'outputs/enem_2020_dia_2/images/questao 177.png',
    32: 'outputs/enem_2020_dia_2/images/questao 180.png',
  },
};

export function getLocalImageRelativePath(pdfId: string, page: number): string | null {
  return localPageImageMap[pdfId]?.[page] ?? null;
}

