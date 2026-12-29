"""Stable Windows entry point. Never import modules from a downloaded app."""
from desktop_updater import supervise
import os
import sys
from pathlib import Path

from desktop_supervisor import WindowsPlayer
import release_channel
from update_state import Build, Target


def run():
    root = Path(__file__).resolve().parents[1]
    home = Path(os.environ['LOCALAPPDATA'])/'HeroesAsync/WindowsPlayer'
    target = Target('Windows','x86_64',tuple(sys.getwindowsversion()[:3]))
    baseline = Build('0'*64,'app',target.system,target.cpu,(10,0),release_channel.BASE_SEQUENCE)
    channel = release_channel.Channel(home,target)
    player = WindowsPlayer(root,dict(os.environ,HEROES_UPDATE_PIPE='1'),channel.folder/'packages')
    player.arguments = sys.argv[2:]
    return supervise(player,channel,baseline)


if __name__=='__main__':
    sys.exit(run())
