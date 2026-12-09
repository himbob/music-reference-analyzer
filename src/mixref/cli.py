"""Command-line interface for reproducible local analyses and report generation."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
from . import __version__
from .model import Project, Settings, MODES
from .project import run, DEFAULT_CACHE
from .report import write


def main(argv=None):
    """Parse inputs, run the shared engine, and return shell-friendly status."""
    parser=argparse.ArgumentParser(prog='mixref',description=__doc__); parser.add_argument('--version',action='version',version=__version__)
    src=parser.add_mutually_exclusive_group(required=True);src.add_argument('--project',type=Path);src.add_argument('--target',type=Path)
    parser.add_argument('--reference',type=Path);parser.add_argument('--name',default='Mix comparison');parser.add_argument('--mode',choices=MODES,default='complete');parser.add_argument('--match-lufs',type=float,default=-23);parser.add_argument('--threads',type=int,default=1);parser.add_argument('--output',type=Path,default=Path('reports'));parser.add_argument('--cache',type=Path,default=DEFAULT_CACHE);parser.add_argument('--no-cache',action='store_true');parser.add_argument('--previous',type=Path);parser.add_argument('--nice',type=int,default=0,help='Optional Unix scheduling priority reduction (0–19)');args=parser.parse_args(argv)
    try:
        if args.nice:
            if not 0<=args.nice<=19:raise ValueError('--nice must be 0–19')
            if hasattr(os,'nice'):os.nice(args.nice)
        if args.project:
            if args.reference:raise ValueError('--reference is only used with --target')
            project=Project.load(args.project)
        else:
            if not args.reference:raise ValueError('--target requires --reference')
            project=Project.from_dict({'name':args.name,'target':{'mix':str(args.target)},'reference':{'mix':str(args.reference)}})
        prev=json.loads(args.previous.read_text()) if args.previous else None
        report=run(project,Settings(args.mode,args.match_lufs,args.threads),None if args.no_cache else args.cache,lambda s:print(s,flush=True),prev)
        result=write(report,args.output);print(f'Report: {result / "report.html"}');print(f'Cache: {report["cache"]}');return 0
    except (Exception,KeyboardInterrupt) as exc:
        print(f'Analysis stopped: {type(exc).__name__}: {exc}',file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
