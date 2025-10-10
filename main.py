# Coded by Tea S.
# 2025

# @formatter:on
from random import randint

from collections import namedtuple
from machine import Pin, PWM, freq
import utime
import neopixel
import json
import os

# Overlock pico to max cpu freq
# freq(180000000)

# Hardcoded config file for if it doesnt exist on the pico
config = {"buttons":
    {
        "trigger1": 0,
        "trigger2": 2,
        "reload": 3, },
    "lights": {
        'top-barrel': {'length': 2, 'pin': 10, 'flicker': False},
        'bottom-barrel': {'length': 5, 'pin': 4, 'flicker': False},
        'ammo-count': {'length': 8, 'pin': 6, 'flicker': False},
        'frame-1' : {'length': 8, 'pin': 7, 'flicker': False},
        'frame-2' : {'length': 10, 'pin': 8, 'flicker': False},
    },
    "colors": { 
        'heating': [[255, 80, 0], [0, 0, 0]],
        'normal': [[72, 209, 100], [255, 255, 255]],
        'hot': [[225, 0, 0], [1, 1, 1]],
        'flash': [[50, 255, 20], [15, 15, 15]],
        'yellow': [[225, 255, 0], [15, 15, 15]],
        'red': [[255, 0, 0], [15, 15, 15]],
        'ammo-normal': [[72, 209, 100], [255, 255, 255]],
        'ammo-yellow': [[255, 255, 0], [255, 255, 255]],
        'ammo-red': [[255, 0, 0], [15, 15, 15]],
    },
    "servos": {"barrel": {"invert": False, "start": 1, "speed": 100, "curpos": 2, "end": 50, "pin": 12}},
    "state": "Main",
    "maxAmmo": "12"}

# Load config file from system (it holds all the servo settings and current position so the servos dont judder when it turns back on)
if "config" in os.listdir():
    try:
        file = open("config", "r")
        readConfig = json.loads(file.readline())
        if readConfig != config:
            print("Config file changed, recreating")
            file = open("config", "wb")
            file.write(json.dumps(config))
        else:
            config = readConfig
        file.close()
    except ValueError:
        # Problem reading config file, recreate it using the above hardcoded config file
        print("Unable to read config file...Recreating")
        file = open("config", "wb")
        file.write(json.dumps(config))
        file.close()
else:
    # Create config file if it doesn't exist
    file = open("config", "wb")
    file.write(json.dumps(config))
    file.close()


def saveSettings(wherefrom=""):
    print("save - " + wherefrom)
    print(config)
    file = open("config", "wb")
    file.write(json.dumps(config))
    file.close()


print(config)

# ===========================START OF CLASSES ==================================


# Class for controlling and setting servo settings, pass in a config file with all the settings of the servo
class Servo:
    def __init__(self, config):
        self.speed = config['speed']
        self.posMin = config['start']
        self.posMax = config['end']
        self.pin = config['pin']
        self.invert = config['invert']
        self.config = config
        self.targetAngle = config['curpos']
        self.angle = config['curpos']
        self.pwm = PWM(Pin(self.pin, Pin.OUT))
        self.pwm.freq(50)
        self.immediate_moving = False  # Flag to prevent update loop interference
        self.turnoff_timer = None  # Timer for delayed turn-off

    def setPos(self, angle, immediate=False):
        """
        Set the position of the servo motor

        Parameters:
            angle (float): The desired angle for the servo motor in degrees from 0 to 180.
            immediate (bool, optional): If True, the servo motor will immediately move to the specified angle. If False, the servo motor will move to the specified angle gradually. Defaults to False.

        Returns:
            None
        """
        # Allow immediate movements even when servo is moving, but require servo to be stopped for gradual movements
        if immediate or not self.isMoving():
            # Apply bounds checking first, before any movement logic
            if angle > self.posMax:
                angle = self.posMax
            elif angle < self.posMin:
                angle = self.posMin
                
            if round(angle) != round(self.angle):
                if immediate:
                    self.angle = angle
                    self.targetAngle = angle
                    self._moveServo(angle)
                    self.immediate_moving = True  # Set flag to prevent update interference
                    # Start timer for delayed turn-off (500ms delay)
                    self.turnoff_timer = Timer(0, 50, 1)  # 50 frames = ~500ms at 100fps
                else:
                    self.targetAngle = angle
                    self.immediate_moving = False  # Clear flag for gradual movement
                # save angle to config file here

    def setMin(self, min):
        """
        Sets the minimum value for the position and updates the position accordingly.

        Parameters:
            min (int): The minimum value for the position.

        Returns:
            None
        """
        self.posMin = min
        self.setPos(min)

    def setMax(self, max):
        """
        Set the maximum value for the position.

        Parameters:
            max (int): The maximum value for the position.

        Returns:
            None
        """
        self.posMax = max
        self.setPos(max)

    def setSpeed(self, speed):
        """
        Set the speed of the object.

        Parameters:
            speed (int): The desired speed of the object.

        Returns:
            None
        """
        if speed != self.speed:
            self.speed = speed

    def getSpeed(self):
        """
        Get the speed of the object.

        Returns:
            The speed of the object.
        """
        return self.speed

    def setInvert(self, invert):
        self.invert = invert

    def update(self):
        # Skip update if we just did an immediate movement to prevent interference
        if self.immediate_moving:
            self.immediate_moving = False  # Clear the flag after one frame
            return
            
        # Check if we have a turn-off timer running
        if self.turnoff_timer is not None:
            if self.turnoff_timer.update(True):
                # Timer finished, turn off servo if near closed position
                if abs(self.angle - self.posMin) < 5:
                    self.turnOff()
                self.turnoff_timer = None  # Clear the timer
            return  # Don't do normal movement while timer is running
            
        if self.isMoving():
            if self.angle < self.targetAngle:
                self.angle += (self.speed / 100)
            elif self.angle > self.targetAngle:
                self.angle -= (self.speed / 100)
            self._moveServo(int(self.angle))
        else:
            # Turn off servo when not moving to prevent buzzing
            # Only turn off when near closed position to prevent buzzing
            if abs(self.angle - self.posMin) < 5:
                self.turnOff()

    def _moveServo(self, degrees):
        # limit degrees between 0 and 180
        if degrees > 180:
            degrees = 180
        if degrees < 0:
            degrees = 0
        if self.invert:
            degrees = (180 + 0) - degrees
        # set max and min duty
        maxDuty = 9000
        minDuty = 1500
        # new duty is between min and max duty in proportion to its value
        newDuty = minDuty + (maxDuty - minDuty) * (degrees / 180)
        # servo PWM value is set
        self.pwm.duty_u16(int(newDuty))
    
    def turnOff(self):
        """Turn off the servo PWM to prevent buzzing when not moving"""
        self.pwm.duty_u16(0)

    def isMoving(self):
        if round(self.angle) == round(self.targetAngle):
            return False
        else:
            return True

    def open(self, immediate=False):
        self.setPos(self.posMax, immediate=immediate)

    def close(self, immediate=False):
        self.setPos(self.posMin, immediate=immediate)
        # Need to improve this, only works if the servo was set using open() or close()

    def toggle(self):
        if round(self.angle) == round(self.posMax):
            self.close()
        if round(self.angle) == round(self.posMin):
            self.open()

    def saveCurPos(self):
        self.config['curpos'] = self.targetAngle
        saveSettings("savecurpos")


# New Pixel class with clean frame-based animation system
class Pixel:
    def __init__(self, brightness=50, color=[[255, 255, 255], [255, 255, 255]]):
        # Current state
        self.color = list(color[0])  # [R, G, B]
        self.flash_color = list(color[1])  # [R, G, B] for flicker effect
        self.brightness = max(0, min(100, brightness))
        
        # Animation state
        self.animating_color = False
        self.animating_brightness = False
        self.color_start = None
        self.color_target = None
        self.brightness_start = None
        self.brightness_target = None
        
        # Effects state
        self.flicker_enabled = False
        self.flicker_timer = 0
        self.flicker_duration = 0
        self.warble_enabled = False
        self.warble_offset = 0
        self.warble_speed = 0.1
        
    def setColor(self, color):
        """Set color immediately"""
        self.color = list(color[0])
        self.flash_color = list(color[1])
        self.animating_color = False
        
    def setBrightness(self, brightness):
        """Set brightness immediately"""
        self.brightness = max(0, min(100, brightness))
        self.animating_brightness = False
        
    def animateColor(self, target_color, frame=None, total_frames=None, timer=None):
        """Animate color from current to target over frames or timer"""
        if timer is not None:
            # Use timer to calculate frame and total_frames
            current_frame = timer.getState()
            total_frames = timer.end
        else:
            current_frame = frame
            total_frames = total_frames
            
        if current_frame >= total_frames:
            # Animation complete
            self.setColor(target_color)
            return
            
        if not self.animating_color:
            # Start new animation
            self.color_start = list(self.color)
            self.color_target = list(target_color[0])
            self.flash_color_start = list(self.flash_color)
            self.flash_color_target = list(target_color[1])
            self.animating_color = True
            
        # Calculate progress (0.0 to 1.0)
        progress = current_frame / total_frames
        
        # Interpolate color
        for i in range(3):
            self.color[i] = int(self.color_start[i] + (self.color_target[i] - self.color_start[i]) * progress)
            self.flash_color[i] = int(self.flash_color_start[i] + (self.flash_color_target[i] - self.flash_color_start[i]) * progress)
            
    def animateBrightness(self, target_brightness, frame=None, total_frames=None, timer=None):
        """Animate brightness from current to target over frames or timer"""
        if timer is not None:
            # Use timer to calculate frame and total_frames
            current_frame = timer.getState()
            total_frames = timer.end
        else:
            current_frame = frame
            total_frames = total_frames
            
        if current_frame >= total_frames:
            # Animation complete
            self.setBrightness(target_brightness)
            return
            
        if not self.animating_brightness:
            # Start new animation
            self.brightness_start = self.brightness
            self.brightness_target = max(0, min(100, target_brightness))
            self.animating_brightness = True
            
        # Calculate progress (0.0 to 1.0)
        progress = current_frame / total_frames
        
        # Interpolate brightness
        self.brightness = int(self.brightness_start + (self.brightness_target - self.brightness_start) * progress)
        
    def setFlicker(self, enabled=True, duration_range=(2, 6)):
        """Enable/disable flicker effect"""
        self.flicker_enabled = enabled
        if enabled:
            self.flicker_duration = randint(duration_range[0], duration_range[1])
            self.flicker_timer = 0
            
    def setWarble(self, enabled=True, speed=0.1, offset=0, waves=1, depth=0.3, pixel_index=0, total_pixels=1):
        """Enable/disable warble effect with spatial waves"""
        self.warble_enabled = enabled
        self.warble_speed = speed
        self.warble_offset = offset  # Each pixel gets a different offset
        self.warble_waves = waves  # Number of wave peaks across the strip
        self.warble_depth = depth  # How deep the wave variations are (0.0 to 1.0)
        self.pixel_index = pixel_index  # This pixel's position in the strip
        self.total_pixels = total_pixels  # Total number of pixels in the strip
        
    def update(self):
        """Update effects and return current RGB color"""
        # Update flicker
        if self.flicker_enabled:
            self.flicker_timer += 1
            if self.flicker_timer >= self.flicker_duration:
                self.flicker_timer = 0
                self.flicker_duration = randint(2, 8)  # Fast flicker
                
        # Update warble
        if self.warble_enabled:
            self.warble_offset += self.warble_speed
            
        # Calculate final brightness with effects
        final_brightness = self.brightness
        
        # Apply warble effect with spatial waves
        if self.warble_enabled:
            import math
            # Create spatial wave pattern across the pixel strip
            # Position of this pixel in the wave (0.0 to 1.0 across the strip)
            pixel_position = self.pixel_index / max(1, self.total_pixels - 1)
            
            # Create wave pattern with specified number of peaks
            wave_value = math.sin(pixel_position * self.warble_waves * 2 * math.pi + self.warble_offset)
            
            # Apply depth: range from (1.0 - depth) to (1.0 + depth)
            warble_factor = wave_value * self.warble_depth + 1.0
            final_brightness = int(final_brightness * warble_factor)
            
        # Choose color (flicker or normal)
        if self.flicker_enabled and self.flicker_timer < 1:  # Flash for 1 frame (fast flicker)
            # During flicker, use a bright white flash
            current_color = [255, 255, 255]  # Bright white flash
        else:
            # Use the animated color
            current_color = self.color
        
        # Apply brightness (no extra flicker brightness since we're flickering color)
        flicker_brightness = final_brightness

        # Apply brightness and return RGB tuple
        return tuple([int(c * flicker_brightness / 100) for c in current_color])


# New NeoLight class with unified animation and effects system
class NeoLight:
    def __init__(self, config):
        self.config = config
        self.pin = config['pin']
        self.length = config['length']
        self.np = neopixel.NeoPixel(Pin(config['pin']), config['length'])
        
        # Initialize pixels
        self.pixels = []
        for i in range(self.length):
            pixel = Pixel(brightness=50, color=[[255, 255, 255], [255, 255, 255]])
            self.pixels.append(pixel)
            
        # Global effects
        self.global_flicker = False
        self.global_warble = False

    def update(self):
        """Update all pixels and write to NeoPixel strip"""
        for index, pixel in enumerate(self.pixels):
            self.np[index] = pixel.update()
        self.np.write()

    def setColor(self, color):
        """Set color for all pixels immediately"""
        for pixel in self.pixels:
            pixel.setColor(color)
            
    def setColorRange(self, color, start, end):
        """Set color for a range of pixels immediately"""
        for index in range(max(0, start), min(self.length, end + 1)):
            self.pixels[index].setColor(color)
            
    def setPixelColor(self, color, pixel_index):
        """Set color for a specific pixel immediately"""
        if 0 <= pixel_index < self.length:
            self.pixels[pixel_index].setColor(color)
            
    def setBrightness(self, brightness):
        """Set brightness for all pixels immediately"""
        for pixel in self.pixels:
            pixel.setBrightness(brightness)
            
    def setBrightnessRange(self, brightness, start, end):
        """Set brightness for a range of pixels immediately"""
        for index in range(max(0, start), min(self.length, end + 1)):
            self.pixels[index].setBrightness(brightness)
            
    def animateColor(self, target_color, frame=None, total_frames=None, timer=None):
        """Animate color for all pixels over frames or timer"""
        for pixel in self.pixels:
            pixel.animateColor(target_color, frame, total_frames, timer)
            
    def animateColorRange(self, target_color, start, end, frame, total_frames):
        """Animate color for a range of pixels over frames"""
        for index in range(max(0, start), min(self.length, end + 1)):
            self.pixels[index].animateColor(target_color, frame, total_frames)
            
    def animateBrightness(self, target_brightness, frame=None, total_frames=None, timer=None):
        """Animate brightness for all pixels over frames or timer"""
        for pixel in self.pixels:
            pixel.animateBrightness(target_brightness, frame, total_frames, timer)
            
    def animateBrightnessRange(self, target_brightness, start, end, frame, total_frames):
        """Animate brightness for a range of pixels over frames"""
        for index in range(max(0, start), min(self.length, end + 1)):
            self.pixels[index].animateBrightness(target_brightness, frame, total_frames)
            
    def setGradient(self, start_color, end_color, start_pixel=0, end_pixel=None):
        """Create a smooth gradient from start_color to end_color across pixels"""
        if end_pixel is None:
            end_pixel = self.length - 1
            
        start_pixel = max(0, start_pixel)
        end_pixel = min(self.length - 1, end_pixel)
        
        if start_pixel == end_pixel:
            self.pixels[start_pixel].setColor(start_color)
            return
            
        # Calculate gradient for each pixel
        for i in range(start_pixel, end_pixel + 1):
            progress = (i - start_pixel) / (end_pixel - start_pixel)
            
            # Interpolate color
            color = []
            flash_color = []
            for j in range(3):  # RGB components
                color.append(int(start_color[0][j] + (end_color[0][j] - start_color[0][j]) * progress))
                flash_color.append(int(start_color[1][j] + (end_color[1][j] - start_color[1][j]) * progress))
                
            self.pixels[i].setColor([color, flash_color])
            
    def animateGradient(self, start_color, end_color, frame, total_frames, start_pixel=0, end_pixel=None):
        """Animate a gradient from start_color to end_color over frames"""
        if end_pixel is None:
            end_pixel = self.length - 1
            
        start_pixel = max(0, start_pixel)
        end_pixel = min(self.length - 1, end_pixel)
        
        if start_pixel == end_pixel:
            self.pixels[start_pixel].animateColor(start_color, frame, total_frames)
            return
            
        # Calculate gradient for each pixel
        for i in range(start_pixel, end_pixel + 1):
            progress = (i - start_pixel) / (end_pixel - start_pixel)
            
            # Interpolate color
            color = []
            flash_color = []
            for j in range(3):  # RGB components
                color.append(int(start_color[0][j] + (end_color[0][j] - start_color[0][j]) * progress))
                flash_color.append(int(start_color[1][j] + (end_color[1][j] - start_color[1][j]) * progress))
                
            self.pixels[i].animateColor([color, flash_color], frame, total_frames)
            
    def setFlicker(self, enabled=True, duration_range=(5, 20)):
        """Enable/disable flicker effect for all pixels"""
        self.global_flicker = enabled
        for pixel in self.pixels:
            pixel.setFlicker(enabled, duration_range)
            
    def setFlickerRange(self, enabled=True, start=0, end=None, duration_range=(5, 20)):
        """Enable/disable flicker effect for a range of pixels"""
        if end is None:
            end = self.length - 1
        for index in range(max(0, start), min(self.length, end + 1)):
            self.pixels[index].setFlicker(enabled, duration_range)
            
    def setWarble(self, enabled=True, speed=0.1, waves=3, depth=0.3):
        """Enable/disable warble effect for all pixels with spatial waves"""
        self.global_warble = enabled
        for i, pixel in enumerate(self.pixels):
            # Each pixel gets its position in the strip for spatial waves
            pixel.setWarble(enabled, speed, 0, waves, depth, i, self.length)
            
    def setWarbleRange(self, enabled=True, start=0, end=None, speed=0.1, waves=3, depth=0.3):
        """Enable/disable warble effect for a range of pixels with spatial waves"""
        if end is None:
            end = self.length - 1
        for index in range(max(0, start), min(self.length, end + 1)):
            # Each pixel gets its position in the strip for spatial waves
            self.pixels[index].setWarble(enabled, speed, 0, waves, depth, index, self.length)


# Class for handling input buttons, you can set if it should fire off once or press and hold to continually output true after a predefined timeout.
class Button:
    """
    Initalizes a new button

    Args:
        pin (int): The pin number.
        single (bool, optional): Indicates whether the button is single-click only. Defaults to False.

    Returns:
        None
    """

    def __init__(self, pin, single=False):
        self.single = single
        self.pin = pin
        self.lock = False
        self.button = Pin(pin, Pin.IN, Pin.PULL_DOWN)
        self.held = False

    def getState(self, single=True):
        """
        Gets the state of the button.

        Parameters:
            single (bool): Whether the button is single-click only (returns true once)

        Returns:
            bool: The state of the button.
        """
        if self.button.value():
            self.held = True
            if not self.lock:
                self.lock = True
                return True
            else:
                if not single:
                    return True
                return False
        else:
            self.lock = False
            self.held = False
            return False

    def getHeld(self):
        return self.held

    def reset(self):
        self.lock = True


# Basic timer class to count down things and call a method when it reaches its goal
class Timer:
    def __init__(self, start, end, interval, functions=[]):
        self.end = end
        self.start = start
        self.current = start
        self.interval = interval
        self.functions = functions

    def update(self, do):
        if do:
            if self.interval > 0:
                if self.current <= self.end:
                    self.current = self.current + self.interval
            else:
                if self.current >= self.start:
                    self.current = self.current + self.interval
        if self.current >= self.end:
            for function in self.functions:
                if callable(function):
                    function()
            return True
        else:
            return False

    def reset(self):
        self.current = self.start

    def getState(self):
        return self.current

    def setStartEnd(self, start, end):
        self.start = start
        self.end = end


buttons = {}
# Initialize all the buttons
for button in config['buttons']:
    buttons[button] = Button(config['buttons'][button], True)


# =============================== METHODS ==================================
def set_pixel_line_gradient(pixel1, pixel2, left_rgb, right_rgb, light):
    if pixel2 - pixel1 == 0:
        return
    right_pixel = max(pixel1, pixel2)
    left_pixel = min(pixel1, pixel2)

    r_diff = right_rgb[0] - left_rgb[0]
    g_diff = right_rgb[1] - left_rgb[1]
    b_diff = right_rgb[2] - left_rgb[2]
    for i in range(right_pixel - left_pixel):
        fraction = i / (right_pixel - left_pixel)
        red = round(r_diff * fraction + left_rgb[0])
        green = round(g_diff * fraction + left_rgb[1])
        blue = round(b_diff * fraction + left_rgb[2])
        light.setPixelColor([[red, green, blue], [0, 0, 0]], left_pixel + i)




def changeState(toChange):
    global state
    state = toChange


# Initialize all the NeoPixels with better organization
lights = {}

# Initialize all lights
for light_name in config['lights']:
    lights[light_name] = NeoLight(config['lights'][light_name])

# Organize lights by purpose for easier management
barrel_lights = ['top-barrel', 'bottom-barrel']
frame_lights = ['frame-1', 'frame-2']
ammo_lights = ['ammo-count']

# Set initial states
for light_name in lights:
    lights[light_name].setBrightness(10)
    if light_name in ammo_lights:
        lights[light_name].setColor(config['colors']['ammo-normal'])
    else:
        lights[light_name].setColor(config['colors']['normal'])

barrelServo = Servo(config['servos']['barrel'])
barrelServo.close(immediate=True)
barrelServo.update()

class State():
    def __init__(self, saveState=False):
        self.saveState = saveState

    def enter(self, sm):
        pass

    def update(self, sm):
        pass

    def exit(self, sm):
        pass


# ========= States ===============
class Main(State):
    def __init__(self):
        self.printTimer = Timer(0, 200, 1)
        super().__init__()

    def enter(self, sm):
        sm.setAllLights(color=config['colors']['normal'], brightness=5, flicker=False, warble=False)
        pass

    def update(self, sm):
        if sm.ammo == 0:
            sm.changeState(NoAmmo())
            return
        if buttons['trigger1'].getState(True):
            sm.changeState(Fire())
        if buttons['reload'].getState(True):
            sm.changeState(BarrelOpen())
        if buttons['trigger2'].getState(True):
            sm.changeState(LongFire())


class NoAmmo(State):
    def __init__(self):
        super().__init__()
    def enter(self, sm):
        sm.setAllLights(color=config['colors']['ammo-red'], brightness=25, flicker=False, warble={'waves': 5, 'depth': 0.7})
        pass
    def update(self, sm):
        if buttons['reload'].getState(True):
            sm.changeState(BarrelOpen())
        pass
class LongFire(State):
    def __init__(self):
        super().__init__()
    def enter(self, sm):
        self.fireLength = Timer(0, 50, 1)
        self.ammoTimer = Timer(0, 5, 1)  # Decrement ammo every 5 frames
    def update(self, sm):
        if buttons['trigger2'].getState(False):
            # Set the base animation first
            sm.setBarrelLights(color=config['colors']['flash'], brightness=100, animate_color=True, animate_brightness=True, timer=self.fireLength)
            
            # Only change flicker when the state actually changes
            if self.fireLength.getState() >= 90:
                if not hasattr(self, 'flicker_enabled') or not self.flicker_enabled:
                    sm.setBarrelLights(flicker=True)
                    self.flicker_enabled = True
            else:
                if not hasattr(self, 'flicker_enabled') or self.flicker_enabled:
                    sm.setBarrelLights(flicker=False)
                    self.flicker_enabled = False

            self.fireLength.update(True)
            if self.ammoTimer.update(True):
                if sm.ammo > 0:
                    sm.ammo -= 1
                    self.ammoTimer.reset()
                else:
                    sm.changeState(LongFireEnd())
                    return
        else:
            sm.ammo = int(config['maxAmmo'])
            sm.changeState(Main())
            return  # Exit early to prevent animation after state change
        
class LongFireEnd(State):
    def __init__(self):
        super().__init__()
    def enter(self, sm):
        sm.ammo = 1
        sm.fireDelay = Timer(0, 5, 1)
        sm.setBarrelLights(flicker=True)
        pass
    def update(self, sm):
        if buttons['trigger2'].getState(False):
            pass
        else:
            sm.setBarrelLights(color=config['colors']['normal'], brightness=0)
            if sm.fireDelay.update(True):
                sm.changeState(Fire())
        pass
class Fire(State):
    def __init__(self):
        super().__init__()

    def enter(self, sm):
        self.flashTimer = Timer(0, 3, 1)
        self.transitionTimer = Timer(0,10, 1)
        sm.ammo -= 1
        sm.setBarrelLights(color=config['colors']['flash'], brightness=100)
        pass
    def update(self, sm):
        if self.flashTimer.update(True):
            # lights OFF
            sm.setBarrelLights(color=config['colors']['normal'], brightness=25)
            sm.changeState(Main())
        pass
class Reload(State):
    def __init__(self):
        super().__init__()
    def enter(self, sm):
        self.servoTimer = Timer(0, 40, 1)
        pass
    def update(self, sm):
        if self.servoTimer.update(True):
            sm.changeState(ReloadLightAnimation())
        pass
class ReloadLightAnimation(State):
    def __init__(self):
        super().__init__()
        self.reloadTimer = Timer(0, 3, 1)  # Timer for reload animation
        self.animationStep = 0
        self.maxAmmo = int(config['maxAmmo'])
        
    def enter(self, sm):
        # Start reload animation from current ammo to max
        self.animationStep = sm.ammo
        self.reloadTimer.reset()
        pass
        
    def update(self, sm):
        # Animate ammo counter filling up
        if self.reloadTimer.update(True):
            # Calculate animated ammo count (starts at 0, goes to max)
            animatedAmmo = min(self.animationStep, self.maxAmmo)
            sm.ammo = animatedAmmo
            
            # Increment animation step
            self.animationStep += 1
            
            # When animation is complete, set to max ammo and return to Main
            if self.animationStep > self.maxAmmo:
                sm.ammo = self.maxAmmo
                sm.changeState(Main())
            
            self.reloadTimer.reset()
        pass
    def exit(self, sm):
        barrelServo.close(immediate=True)
        pass
class BarrelOpen(State):
    def __init__(self):
        super().__init__()
    def enter(self, sm):
        barrelServo.open(immediate=True)
        pass
    def update(self, sm):
        if buttons['reload'].getState(True):
            sm.changeState(Reload())
        pass



class StateMachine:
    def __init__(self, starting):
        self.currentState = None
        # Settings
        self.normalBrightness = 15
        self.ammo = int(config['maxAmmo'])
        self.changeState(starting)
        self.barrelOpen = False
        self.printTimer = Timer(0, 10, 1)

    def changeState(self, state):
        """
        Change the current state of the state machine to the specified state.
        if state has variable called saveState and it is true, saves state to config file

        Parameters:
            state (State): The new state to be set.

        Returns:
            None
        """
        if self.currentState:
            self.currentState.exit(self)
            # Save new state on exiting old state
            if self.currentState.saveState:
                config['state'] = type(state).__name__
                saveSettings()

        self.currentState = state

        if self.currentState:
            self.currentState.enter(self)
            if self.currentState.saveState:
                config['state'] = type(state).__name__
                saveSettings()

    def getCurrentState(self):
        return self.currentState

    def update(self):
        self.currentState.update(self)

        # Update servo
        barrelServo.update()

        # Only render ammo lights if not in NoAmmo state
        if not isinstance(self.currentState, NoAmmo):
            self.renderAmmoLights(self.ammo)
        for light in lights:
            lights[light].update()
        self.printSlowly([self.currentState])

    def printSlowly(self, msgs=[]):
        if self.printTimer.update(True):
            # Debug output removed
            print(msgs)
            self.printTimer.reset()
    
    # Clean light control system
    def _applyLightSettings(self, light_names, settings):
        """Internal method to apply settings to a list of lights"""
        for light_name in light_names:
            light = lights[light_name]
            
            # Handle color
            if 'color' in settings:
                if 'animate_color' in settings and settings['animate_color']:
                    light.animateColor(settings['color'], 
                                     settings.get('frame'), 
                                     settings.get('total_frames'), 
                                     settings.get('timer'))
                else:
                    light.setColor(settings['color'])
            
            # Handle brightness
            if 'brightness' in settings:
                if 'animate_brightness' in settings and settings['animate_brightness']:
                    light.animateBrightness(settings['brightness'], 
                                          settings.get('frame'), 
                                          settings.get('total_frames'), 
                                          settings.get('timer'))
                else:
                    light.setBrightness(settings['brightness'])
            
            # Handle effects
            if 'flicker' in settings:
                light.setFlicker(settings['flicker'])
            if 'warble' in settings:
                if isinstance(settings['warble'], dict):
                    light.setWarble(True, **settings['warble'])
                else:
                    light.setWarble(settings['warble'])
    
    def setBarrelLights(self, **settings):
        """Set barrel lights with clean settings dict"""
        self._applyLightSettings(barrel_lights, settings)
    
    def setFrameLights(self, **settings):
        """Set frame lights with clean settings dict"""
        self._applyLightSettings(frame_lights, settings)
    
    def setAmmoLights(self, **settings):
        """Set ammo lights with clean settings dict"""
        self._applyLightSettings(ammo_lights, settings)
    
    def setAllLights(self, **settings):
        """Set all lights with clean settings dict"""
        self._applyLightSettings(lights.keys(), settings)
    
    def setAllLightsExceptAmmo(self, **settings):
        """Set all lights except ammo with clean settings dict"""
        non_ammo_lights = [name for name in lights.keys() if name not in ammo_lights]
        self._applyLightSettings(non_ammo_lights, settings)
    def renderAmmoLights(self, ammo):
        light = lights['ammo-count']
        max_ammo = int(config['maxAmmo'])
        
        # Ensure ammo is an integer
        ammo = int(ammo)
        
        # Get base colors from config
        normal_color = config['colors']['ammo-normal']
        yellow_color = config['colors']['ammo-yellow'] 
        red_color = config['colors']['ammo-red']

        # Set all pixels initially to off
        light.setBrightness(self.normalBrightness)
        
        # Color transition thresholds
        red_threshold = 1    # Only at 1 ammo starts transitioning to red
        yellow_threshold = 6 # Below 6 ammo starts transitioning to yellow
        
        # Map 12 ammo levels to 8 pixels with alternating brightness
        # Each pixel represents 1.5 ammo levels (12/8 = 1.5)
        for i in range(light.length):
            # Calculate which ammo range this pixel represents
            # Pixel 0: ammo 11-12, Pixel 1: ammo 9-10, Pixel 2: ammo 7-8, etc.
            ammo_start = max_ammo - (i + 1) * 1.5
            ammo_end = max_ammo - i * 1.5
            
            # Determine if this pixel should be lit and at what brightness
            pixel_brightness = 0
            if ammo <= ammo_start:
                # Full brightness - this ammo level is completely consumed
                pixel_brightness = self.normalBrightness
            elif ammo < ammo_end:
                # Half brightness - this ammo level is partially consumed
                pixel_brightness = self.normalBrightness // 2
            
            if pixel_brightness > 0:
                # This pixel should be lit
                light.pixels[i].setBrightness(pixel_brightness)
                
                # Determine color based on ammo count
                if ammo <= red_threshold:
                    # Red zone - all pixels red
                    light.setPixelColor(red_color, i)
                elif ammo <= yellow_threshold:
                    # Yellow to red transition zone
                    # Calculate transition factor (0 = full red, 1 = full yellow)
                    transition_factor = (ammo - red_threshold) / (yellow_threshold - red_threshold)
                    # Interpolate between red and yellow
                    red_comp = int(red_color[0][0] * (1 - transition_factor) + yellow_color[0][0] * transition_factor)
                    green_comp = int(red_color[0][1] * (1 - transition_factor) + yellow_color[0][1] * transition_factor)
                    blue_comp = int(red_color[0][2] * (1 - transition_factor) + yellow_color[0][2] * transition_factor)
                    flash_red = int(red_color[1][0] * (1 - transition_factor) + yellow_color[1][0] * transition_factor)
                    flash_green = int(red_color[1][1] * (1 - transition_factor) + yellow_color[1][1] * transition_factor)
                    flash_blue = int(red_color[1][2] * (1 - transition_factor) + yellow_color[1][2] * transition_factor)
                    interpolated_color = [[red_comp, green_comp, blue_comp], [flash_red, flash_green, flash_blue]]
                    light.setPixelColor(interpolated_color, i)
                else:
                    # Normal to yellow transition zone
                    # Calculate transition factor (0 = full yellow, 1 = full normal)
                    transition_factor = (ammo - yellow_threshold) / (max_ammo - yellow_threshold)
                    # Interpolate between yellow and normal
                    red_comp = int(yellow_color[0][0] * (1 - transition_factor) + normal_color[0][0] * transition_factor)
                    green_comp = int(yellow_color[0][1] * (1 - transition_factor) + normal_color[0][1] * transition_factor)
                    blue_comp = int(yellow_color[0][2] * (1 - transition_factor) + normal_color[0][2] * transition_factor)
                    flash_red = int(yellow_color[1][0] * (1 - transition_factor) + normal_color[1][0] * transition_factor)
                    flash_green = int(yellow_color[1][1] * (1 - transition_factor) + normal_color[1][1] * transition_factor)
                    flash_blue = int(yellow_color[1][2] * (1 - transition_factor) + normal_color[1][2] * transition_factor)
                    interpolated_color = [[red_comp, green_comp, blue_comp], [flash_red, flash_green, flash_blue]]
                    light.setPixelColor(interpolated_color, i)
            else:
                # This pixel should be dimly lit with normal color (5% brightness)
                light.pixels[i].setBrightness(5)
                light.setPixelColor(normal_color, i)


# Load into previously saved state:
# Only if one of the "safe" states
if config['state'] == 'Main' or config['state'] == 'Exploded':
    state = config['state']
else:
    state = 'Main'
constructor = globals()[state]

mainLogic = StateMachine(constructor())

# MAIN LOOP
loopstart = utime.time()

while True:
    mainLogic.update()
