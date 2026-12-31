"""Transparent Manim overlay example.

Render:  manim render -t -qh templates/manim/chart_overlay.py GrowthChart
Pipeline: python pipeline.py --input video.mp4 \
            --manim-scene templates/manim/chart_overlay.py:GrowthChart
"""
from manim import (
    Axes, Create, FadeIn, Scene, Text, UP, VGroup, WHITE, YELLOW,
)


class GrowthChart(Scene):
    def construct(self):
        title = Text("Views growth", font_size=44, color=WHITE).to_edge(UP)
        axes = Axes(
            x_range=[0, 6, 1], y_range=[0, 100, 25],
            x_length=8, y_length=4.2,
            axis_config={"color": WHITE},
        )
        curve = axes.plot(lambda x: 4 * x * x + 6 * x + 4, color=YELLOW, stroke_width=8)
        label = Text("First 6 days", font_size=32, color=WHITE).next_to(axes, UP, buff=0.25)
        self.play(FadeIn(title), Create(axes))
        self.play(Create(curve), FadeIn(label))
        self.wait(1)
        self.add(VGroup(title, axes, curve, label))
