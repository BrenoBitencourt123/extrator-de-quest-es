"""
CLI — Ponto de entrada do pipeline.

Uso:
  python -m enem_extractor run --pdf "./Enem 2020 dia 2.pdf" \\
         --out "./out" --year 2020 --day 2 --dpi 350
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(level=level, format=fmt, stream=sys.stdout)


def _cmd_run(args: argparse.Namespace) -> int:
    from .pipeline import run_pipeline

    pdf = Path(args.pdf)
    if not pdf.exists():
        logging.error(f"PDF não encontrado: {pdf}")
        return 1

    out = Path(args.out)

    questions = run_pipeline(
        pdf_path=pdf,
        out_dir=out,
        year=args.year,
        day=args.day,
        dpi=args.dpi,
        save_debug=not args.no_debug,
        use_ocr_fallback=args.ocr,
        force_col_split=args.force_col_split,
    )

    ok = sum(1 for q in questions if q.validation["status"] == "ok")
    nr = sum(1 for q in questions if q.validation["status"] == "needs_review")
    bk = sum(1 for q in questions if q.validation["status"] == "broken")
    print(f"\n[OK] {len(questions)} questao(oes) processada(s)")
    print(f"  ok={ok} | needs_review={nr} | broken={bk}")
    print(f"  Saida: {out.resolve()}")
    print(f"  Manifest: {out / 'manifest.json'}")

    broken = [q for q in questions if q.validation["status"] == "broken"]
    if broken:
        print(f"\n[ATENCAO] {len(broken)} questao(oes) com status BROKEN:")
        for q in broken[:5]:
            print(f"     {q.question_id}: {q.validation['issues']}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enem_extractor",
        description="Extrai questões do ENEM de um PDF oficial",
    )
    sub = parser.add_subparsers(dest="command")

    # ── run ──────────────────────────────────────────────────────────────────
    run_p = sub.add_parser("run", help="Executar o pipeline completo")
    run_p.add_argument(
        "--pdf", required=True, help="Caminho do PDF de entrada"
    )
    run_p.add_argument(
        "--out", required=True, help="Diretório de saída"
    )
    run_p.add_argument(
        "--year", type=int, required=True, help="Ano do ENEM (ex: 2020)"
    )
    run_p.add_argument(
        "--day", type=int, required=True, choices=[1, 2],
        help="Dia da prova (1 ou 2)"
    )
    run_p.add_argument(
        "--dpi", type=int, default=350, help="DPI de renderização (padrão: 350)"
    )
    run_p.add_argument(
        "--no-debug", action="store_true",
        help="Não salvar overlays de debug"
    )
    run_p.add_argument(
        "--ocr", action="store_true",
        help="Usar pytesseract como fallback (requer instalação)"
    )
    run_p.add_argument(
        "--force-col-split", type=int, default=None,
        help="Forçar x de divisão de colunas (px)"
    )
    run_p.add_argument(
        "--verbose", "-v", action="store_true",
        help="Log detalhado (DEBUG)"
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    _setup_logging(getattr(args, "verbose", False))

    if args.command == "run":
        rc = _cmd_run(args)
        sys.exit(rc)
    else:
        parser.print_help()
        sys.exit(1)
