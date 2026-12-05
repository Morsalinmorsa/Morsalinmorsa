"""Morsalin AI VFX Studio: 12 production agents led by a Director.

    python -m studio.agents make "Tara helps Dadu pick up mangoes, teach kindness, 30 seconds"   -> preview + report
    python -m studio.agents approve projects/<name>                                              -> final 1080p (or 4K)
    python -m studio.agents resume projects/<name>                                               -> continue after a crash
    python -m studio.agents status projects/<name>
    python -m studio.agents hardware                                                             -> GPU/RAM profile
    python -m studio.agents tools                                                                -> missing dependencies
    python -m studio.agents evaluate [--agents ...] [--full]                                     -> test + score every agent
"""
AGENT_IDS = ["director", "script_writer", "storyboard_artist", "vfx_artist", "cgi_artist", "animator", "motion_designer",
             "video_editor", "colorist", "voice_artist", "sound_designer", "quality_inspector"]


def crew(log=print):
    from .director import Director
    d = Director(log)
    return {"director": d, **d.crew}
