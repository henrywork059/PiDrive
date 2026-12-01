"""V17 M04 editable fields. No safety acknowledgement, model ID or GPIO pins
are editable through the settings transaction. Existing explicit model and
motor-tuning workflows own their respective operations.
"""
import math
from pisd.core.physical_overlay import PARAMETERS

# path, human label, kind (bool/choice/number/integer), constraints
def n(key, label, lo, hi, step=0.01):
    return (key, label, 'number', [lo, hi, step])
def i(key, label, lo, hi):
    return (key, label, 'integer', [lo, hi, 1])
def b(key, label):
    return (key, label, 'bool', [])
def c(key, label, *choices):
    return (key, label, 'choice', list(choices))

FIELDS = {
    'AI Model': [
        n('ai_mode.update_hz', 'AI prediction FPS', 1, 60, 1),
    ],
    'Camera': [
        i('camera.width','Width',64,3840), i('camera.height','Height',48,2160),
        i('camera.fps','Capture FPS',1,120), i('camera.live_preview_fps','Preview FPS',1,60),
        i('camera.preview_quality','JPEG quality',20,95),
        c('camera.capture_source','Capture source','request','array'),
        c('camera.array_color_order','Array colour order','rgb','bgr','auto'),
        c('camera.format','Pixel format','BGR888','RGB888','XRGB8888','XBGR8888','BGRA8888','RGBA8888'),
        i('camera.buffer_count','Buffer count',1,12), b('camera.queue','Queue'),
        b('camera.hflip','Horizontal flip'), b('camera.vflip','Vertical flip'),
        b('camera.auto_exposure','Auto exposure'), i('camera.exposure_us','Exposure (µs)',100,1000000),
        n('camera.analogue_gain','Analogue gain',0,64), n('camera.exposure_compensation','Exposure compensation',-8,8),
        b('camera.auto_white_balance','Auto white balance'),
        c('camera.awb_mode','White balance mode','auto','normal','daylight','cloudy','tungsten','fluorescent','indoor','incandescent','custom'),
        c('camera.ae_metering_mode','Exposure metering','centre-weighted','center-weighted','centre','center','spot','matrix','custom'),
        c('camera.ae_exposure_mode','Exposure mode','normal','short','long','custom'),
        c('camera.ae_constraint_mode','Exposure constraint','normal','highlight','highlights','shadows','custom'),
        c('camera.noise_reduction_mode','Noise reduction','off','fast','high-quality','high_quality','hq','minimal','zsl'),
        ('camera.scaler_crop','Sensor crop [x,y,width,height] or null','crop',[]),
        n('camera.colour_gains_red','Red gain',0,16), n('camera.colour_gains_blue','Blue gain',0,16),
        n('camera.awb_settle_seconds','White balance settle (s)',0,10),
        n('camera.brightness','Brightness',-1,1), n('camera.contrast','Contrast',0,32),
        n('camera.saturation','Saturation',0,32), n('camera.sharpness','Sharpness',0,16),
        c('manual_drive.preview_mode','Default preview','live','snapshot'),
    ],
    'Overlays': [
        b('manual_drive.overlay.enabled','Show manual overlay'),
        # Slider ranges are UI conveniences only; finite numeric values are
        # intentionally uncapped, matching the existing manual overlay schema.
        ('manual_drive.overlay.turn_rate_visual_scale','Turn tightness','finite',[0,5,.05]),
        ('manual_drive.overlay.path_length_scale','Path length','finite',[0,4,.05]),
        ('manual_drive.overlay.path_width_scale','Path width','finite',[0,2,.05]),
        ('manual_drive.overlay.base_y','Base position','finite',[0,120,1]),
        ('manual_drive.overlay.horizon_y','Horizon position','finite',[-20,100,1]),
        ('manual_drive.overlay.perspective_scale','Perspective','finite',[1,140,1]),
        ('manual_drive.overlay.opacity','Opacity','finite',[0,1,.01]),
        c('manual_drive.physical_overlay.engine','Overlay engine','legacy','physical_v1'),
        *[n('manual_drive.physical_overlay.'+key,label,*PARAMETERS[key][1:]) for key,label in (
            ('camera_height','Camera height'),('pitch','Downward pitch'),('horizontal_fov','Horizontal FOV'),
            ('forward_offset','Forward offset'),('optical_y','Optical centre Y'),
            ('wheel_track','Wheel track'),('corridor_width','Corridor width'),('turn_correction','Turn correction'),
            ('maximum_speed','Maximum speed'),('lookahead','Lookahead time'),('opacity','Opacity'))],
    ],
    'Driving': [
        n('manual_drive.speed','Manual speed',0,1), n('manual_drive.max_speed_limit','Manual speed limit',.1,1),
        i('manual_drive.drag_send_interval_ms','Drag send interval (ms)',40,500),
        c('ai_mode.output_mode','AI output mode','steering_and_throttle','steering_manual_throttle','steering_only'),
        n('ai_mode.max_throttle','AI throttle limit',0,1), n('ai_mode.max_steering','AI steering limit',0,1),
        n('ai_mode.fixed_throttle','Fixed throttle',0,1),
        n('ai_mode.steering_smoothing','Steering smoothing',0,1),
        n('ai_mode.throttle_smoothing','Throttle smoothing',0,1),
        n('ai_mode.manual_mix_percent','Correction mix (%)',0,100,1),
        n('ai_mode.manual_correction_timeout_s','Correction timeout (s)',.1,3),
        b('ai_mode.manual_correction_enabled','Allow advanced correction (still requires live authorization)'),
        n('ai_mode.command_timeout_s','AI command timeout (s)',.2,3),
        b('ai_mode.preview_only_by_default','Preview only by default'),
        c('motor.steering_mode','Steering mode','turn_rate','arcade_mix'),
        n('motor.min_inside_speed','Minimum inside speed',0,.95), b('motor.allow_pivot_turn','Allow pivot'),
        n('motor.steer_mix','Arcade steering mix',0,1),
        c('motor.left_direction','Left direction',-1,1), c('motor.right_direction','Right direction',-1,1),
        c('motor.steering_direction','Steering direction',-1,1),
        n('motor.left_max_speed','Left max speed',0,1), n('motor.right_max_speed','Right max speed',0,1),
        n('motor.left_bias','Left bias',-.35,.35), n('motor.right_bias','Right bias',-.35,.35),
    ],
    'Recording': [n('manual_drive.recording_fps','Recording FPS',.2,30,.1)],
    'Saved Data': [],
    'Diagnostics': [
        c('panel_presentation.theme','Theme','dark','light','contrast'),
        c('panel_presentation.density','Density','compact','comfortable','spacious'),
        n('panel_presentation.fontScale','Font scale',.8,1.25),
        c('panel_presentation.layoutMode','Layout','auto','single','dense','wide'),
        c('panel_presentation.layoutSystem','Layout system','strict-responsive'),
        b('panel_presentation.semanticLayoutLock','Semantic layout lock'),
        c('panel_presentation.previewPriority','Preview priority','fit-view','balanced','compact'),
        c('panel_presentation.topbarMode','Topbar','compact','standard'),
        c('panel_presentation.panelHeaderMode','Panel header','compact','standard','minimal'),
        c('panel_presentation.previewFit','Preview fit','contain','cover'),
        c('panel_presentation.previewAspect','Preview aspect','16 / 9','4 / 3','1 / 1'),
        i('panel_presentation.panelGap','Panel gap',4,26),
        i('panel_presentation.panelRadius','Corner radius',0,28),
        n('panel_presentation.borderStrength','Border strength',0,1),
        n('panel_presentation.panelPadding','Panel padding',.5,1.3),
        n('panel_presentation.buttonScale','Button scale',.75,1.25),
        i('panel_presentation.consoleHeight','Console height',100,420),
        i('panel_presentation.minPanelWidth','Minimum panel width',210,520),
        n('panel_presentation.shadowStrength','Shadow strength',0,1),
        c('panel_presentation.cardAccent','Card accent','subtle','strong'),
        b('panel_presentation.adaptivePanels','Adaptive panels'),
        b('panel_presentation.autoSave','Classic presentation auto-save preference'),
        *[i('panel_presentation.'+role+'Panel'+axis+'Weight',role.title()+' '+axis+' weight',1,4)
          for role in ('status','preview','control','settings','log') for axis in ('H','V')],
    ],
}
ALLOWED = {f[0]: f[2:] for group in FIELDS.values() for f in group}

def validated_partial(changes):
    """Flat, explicit whitelist. Untouched nested and legacy keys survive."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError('No explicit settings changes supplied.')
    partial = {}
    for path, value in changes.items():
        if path not in ALLOWED:
            raise ValueError(f'Not an editable V17 setting: {path}')
        kind, args = ALLOWED[path]
        if kind == 'crop':
            valid = value is None or (isinstance(value,list) and len(value)==4 and
                all(type(v) is int and v>=0 for v in value) and value[2]>0 and value[3]>0)
        elif kind == 'finite':
            try:
                valid = type(value) in (int, float) and math.isfinite(value)
            except OverflowError:
                valid = False
        elif kind == 'bool':
            valid = type(value) is bool
        elif kind == 'choice':
            valid = any(type(value) is type(x) and value == x for x in args)
        else:
            valid = type(value) in (int, float) and math.isfinite(value) and args[0] <= value <= args[1]
            if kind == 'integer':
                valid = valid and int(value) == value
                if valid:
                    value = int(value)
        if not valid:
            raise ValueError(f'Invalid value for {path}')
        target = partial
        pieces = path.split('.')
        for part in pieces[:-1]:
            target = target.setdefault(part,{})
        target[pieces[-1]] = value
    return partial
