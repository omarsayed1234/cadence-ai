"""Line-aware bidi text: preserve logical word order across PDF line/page breaks."""

from reportlab.platypus import Flowable
from reportlab.pdfbase import pdfmetrics
import arabic_reshaper
from bidi.algorithm import get_display, get_base_level


class BidiText(Flowable):
    def __init__(self, text, style, lines=None, direction=None):
        super().__init__()
        self.text = text
        self.style = style
        self.direction = direction or ("R" if get_base_level(text) else "L")
        self._fragment = lines
        self.lines = []
        self.spaceBefore = style.spaceBefore
        self.spaceAfter = style.spaceAfter
        self.keepWithNext = getattr(style, "keepWithNext", False)

    def visual(self, text):
        return get_display(arabic_reshaper.reshape(text), base_dir=self.direction)

    def text_width(self, text):
        return pdfmetrics.stringWidth(
            self.visual(text), self.style.fontName, self.style.fontSize
        )

    def wrap(self, available_width, available_height):
        self.width = available_width
        if self._fragment is not None:
            self.lines = list(self._fragment)
        else:
            self.lines = []
            for paragraph in self.text.splitlines() or [""]:
                current = ""
                for word in paragraph.split():
                    candidate = (current + " " + word).strip()
                    if current and self.text_width(candidate) > available_width:
                        self.lines.append(current)
                        current = ""
                    while self.text_width(word) > available_width and len(word) > 1:
                        low, high = 1, len(word)
                        while low < high:
                            middle = (low + high + 1) // 2
                            if self.text_width(word[:middle]) <= available_width:
                                low = middle
                            else:
                                high = middle - 1
                        self.lines.append(word[:low])
                        word = word[low:]
                    current = (current + " " + word).strip()
                self.lines.append(current)
        self.height = max(1, len(self.lines)) * self.style.leading
        return self.width, self.height

    def split(self, available_width, available_height):
        self.wrap(available_width, available_height)
        count = int(available_height // self.style.leading)
        if count < 1:
            return []
        if count >= len(self.lines):
            return [self]
        first = BidiText("", self.style, self.lines[:count], self.direction)
        rest = BidiText("", self.style, self.lines[count:], self.direction)
        first.spaceAfter = 0
        first.keepWithNext = False
        rest.spaceBefore = 0
        return [first, rest]

    def draw(self):
        canvas = self.canv
        canvas.setFont(self.style.fontName, self.style.fontSize)
        canvas.setFillColor(self.style.textColor)
        y = self.height - self.style.fontSize
        for line in self.lines:
            if self.direction == "R":
                canvas.drawRightString(self.width, y, self.visual(line))
            else:
                canvas.drawString(0, y, self.visual(line))
            y -= self.style.leading
