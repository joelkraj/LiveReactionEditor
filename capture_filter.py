import subprocess
import sys

# Run the test and capture output
cmd = [
    sys.executable, "-c",
    '''
import sys
sys.path.insert(0, '.')
from core.shorts_factory.compositor import export_clip
import logging

# Custom handler to capture and print filter_complex
class FilterCapture(logging.Handler):
    def emit(self, record):
        msg = record.getMessage()
        if 'STRETCH FILTER' in msg or 'filter_complex' in msg.lower():
            print(f"CAPTURED: {msg}", file=sys.stderr)

logging.basicConfig(level=logging.INFO, format='%(message)s')
logging.getLogger().addHandler(FilterCapture())

result = export_clip(
    r'C:\\Users\\Yeyian PC\\Videos\\ContentBot\\shorts_factory\\inbox\\17.mp4',
    289, 319,
    r'C:\\Users\\Yeyian PC\\Videos\\ContentBot\\shorts_factory\\exported\\capture_test.mp4',
    mic_track=0, desktop_track=1
)
print(f'Result: {result}', file=sys.stderr)
    '''
]

result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
print("=== STDERR ===")
print(result.stderr)
if 'STRETCH FILTER' in result.stderr:
    print("\n*** STRETCH FILTER FOUND ***")
else:
    print("\n*** NO STRETCH FILTER - checking for 'Fit-to-height' or normal scaling ***")
    if 'Fit-to-height' in result.stderr:
        print("Fit-to-height scaling used (not stretch)")
    elif 'Scale to fill width' in result.stderr:
        print("Scale to fill width used (not stretch)")
