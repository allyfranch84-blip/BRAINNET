"""Bounded monitor geometry only; never shares pixels, window names or human cursor."""
def observe_monitors():
    try:
        from capability_lab import observe_cursor_monitors
        from global_proprioception import normalize_monitors
        from monitor_navigation import monitor_number
        result=observe_cursor_monitors()
        if result.get('interactive_desktop_verified') is not True:
            return {'status':'UNAVAILABLE','pixels_observed':False}
        monitors=[]
        for monitor in normalize_monitors(result.get('monitors',[])):
            number=monitor_number(monitor['id'])
            if number in (1,2):
                monitors.append({'monitor':number,'rect':list(monitor['rect']),
                                 'primary':bool(monitor.get('primary'))})
        if not monitors or len({m['monitor'] for m in monitors})!=len(monitors):
            return {'status':'INCONCLUSIVE','pixels_observed':False}
        return {'status':'OBSERVED_GEOMETRY','monitors':monitors,'pixels_observed':False}
    except Exception:
        return {'status':'UNAVAILABLE','pixels_observed':False}
