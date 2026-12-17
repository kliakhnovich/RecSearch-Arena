"""Read one physical PDF page with stable line and decimal coordinates."""
import re
import subprocess

DECIMAL = re.compile(r'(?<![.\w])(?:\d+\.\d+|\.\d+)(?![.\d])')


def physical_page(pdf, number):
    # Other form-feed characters can appear in the text layer of a single page.
    return subprocess.check_output(['pdftotext', '-layout', '-f', number, '-l', number,
                                    str(pdf), '-']).decode('utf-8').removesuffix('\f')
