"""Local maintenance and recovery commands; none start network collection."""
import json
from pathlib import Path
import shutil
from . import workstation as ws
from .config import CONFIG
from .store import Store


def register(subparsers):
    parser=subparsers.add_parser('workstation',help='local evidence maintenance, backup and consumer receipts')
    commands=parser.add_subparsers(dest='workstation_command',required=True)
    commands.add_parser('maintain',help='evaluate local follow-ups and watches without collection')
    backup=commands.add_parser('backup',help='create a new consistent backup directory')
    backup.add_argument('path')
    verify=commands.add_parser('verify-backup');verify.add_argument('path')
    restore=commands.add_parser('restore',help='restore into a NEW directory, without replacing live data')
    restore.add_argument('path');restore.add_argument('destination')
    ack=commands.add_parser('ack',help='import an actual Sentinel receipt; never infer acknowledgement')
    ack.add_argument('delivery_id');ack.add_argument('--consumer',default='sentinel');ack.add_argument('--receipt',required=True)
    brief=commands.add_parser('briefing');brief.add_argument('--budget',type=int,default=1200)
    commands.add_parser('sources')
    parser.set_defaults(fn=execute)


def execute(args):
    name=args.workstation_command
    if name in {'verify-backup','restore'}:
        ws.verify_backup(args.path)
        if name=='restore':
            source=Path(args.path).resolve();destination=Path(args.destination).resolve()
            if destination.exists() or destination.is_relative_to(source):
                raise ValueError('Restore to a new directory outside the backup')
            shutil.copytree(source,destination)
            ws.verify_backup(destination)
            result=dict(restored=str(destination),live_store_replaced=False)
        else: result=dict(verified=True)
    else:
        store=Store(CONFIG)
        if name=='maintain':
            ws.maintenance(store);result=ws.worker_health(store)
        elif name=='backup': result=ws.backup(store,args.path)
        elif name=='ack': result=ws.acknowledge(store,args.delivery_id,args.consumer,args.receipt)
        elif name=='briefing': result=ws.briefing(store,budget=args.budget)
        else:
            from .official_sources import directory
            result=directory(store)
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0
