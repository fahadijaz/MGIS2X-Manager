"""Right panel: sketch, facts, labels and attributes of one layer."""
from __future__ import annotations

import flet as ft
import flet.canvas as cv

from ..ops.filter import layer_type_key
from ..ops.groups import ROLE_LABELS, layer_role
from ..ops.sketch import bounds, sketch
from .common import TYPE_LABELS, hint, section_title

SKETCH_W, SKETCH_H = 340, 220
MAX_ROWS = 200


def sketch_canvas(features, theme, width=SKETCH_W, height=SKETCH_H):
    """Outline drawing of ``features`` in their own coordinates (no basemap)."""
    stroke = ft.Paint(color=theme.accent(), stroke_width=1, style=ft.PaintingStyle.STROKE)
    fill = ft.Paint(color=ft.Colors.with_opacity(0.15, theme.accent()), style=ft.PaintingStyle.FILL)
    dot = ft.Paint(color=theme.accent(), style=ft.PaintingStyle.FILL)
    shapes = []
    for kind, pts in sketch(features, width, height):
        if kind == 'point' or len(pts) == 1:
            x, y = pts[0]
            shapes.append(cv.Circle(x, y, 2.5, paint=dot))
            continue
        elems = [cv.Path.MoveTo(pts[0][0], pts[0][1])] + [cv.Path.LineTo(x, y) for x, y in pts[1:]]
        if kind == 'polygon':
            elems.append(cv.Path.Close())
            shapes.append(cv.Path(list(elems), paint=fill))
        shapes.append(cv.Path(elems, paint=stroke))
    return cv.Canvas(shapes=shapes, width=width, height=height)


class PreviewPanel:
    """Callbacks: ``on_close()``, ``on_set_group(layer_index, key)``."""

    def __init__(self, theme, on_close, on_set_group):
        self.t = theme
        self._on_set_group = on_set_group
        self._index = None
        self.title = ft.Text('', size=13, weight=ft.FontWeight.BOLD, color=theme.text(),
                             max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
        self.facts = ft.Text('', size=11, color=theme.muted(), selectable=True)
        self.sketch_box = ft.Container(width=SKETCH_W, height=SKETCH_H, border_radius=6,
                                       border=ft.Border.all(1, theme.border()))
        self.tf_group = ft.TextField(label='Field group', dense=True, expand=True)
        self.labels = ft.Text('', size=11, selectable=True)
        self.table_box = ft.Column(spacing=0)
        self.control = ft.Container(
            width=372, visible=False, padding=ft.Padding.only(left=10),
            border=ft.Border.only(left=ft.BorderSide(1, theme.border())),
            content=ft.Column([
                ft.Row([ft.Container(self.title, expand=True),
                        ft.IconButton(ft.Icons.CLOSE, tooltip='Close preview', on_click=lambda e: on_close())]),
                self.sketch_box,
                self.facts,
                ft.Row([self.tf_group,
                        ft.IconButton(ft.Icons.CHECK, tooltip='Set this layer\'s field group (saved for this project)',
                                      on_click=lambda e: self._apply_group())], spacing=4),
                section_title('Labels', theme),
                self.labels,
                section_title('Attributes', theme),
                ft.Row([self.table_box], scroll=ft.ScrollMode.AUTO),
            ], spacing=8, scroll=ft.ScrollMode.AUTO, expand=True))

    def _apply_group(self):
        key = (self.tf_group.value or '').strip()
        if self._index is not None and key:
            self._on_set_group(self._index, key)

    def show(self, layer, features, epsg=None):
        self._index = layer.index
        self.title.value = layer.name
        b = bounds(features)
        tkey = layer_type_key(layer)
        lines = [f'{TYPE_LABELS.get(tkey, tkey)} · {layer.count} objects · role {ROLE_LABELS[layer_role(layer)]}',
                 f'Raw name: {layer.source_name}']
        if b:
            lines.append(f'Extent: {b[0]:.2f}, {b[1]:.2f} – {b[2]:.2f}, {b[3]:.2f}'
                         + (f' (EPSG {epsg})' if epsg else ''))
        if layer.columns:
            lines.append(f'{layer.db_rows} attribute rows, {len(layer.columns)} columns')
            if layer.db_rows != layer.count:
                lines.append('Object and row counts differ: attributes may be misaligned.')
        self.facts.value = '\n'.join(lines)
        self.tf_group.value = layer.group or ''
        try:
            self.sketch_box.content = sketch_canvas(features, self.t) if features else \
                ft.Container(hint('No geometry to draw.', self.t), padding=10)
        except Exception as ex:  # drawing must never break the browser
            self.sketch_box.content = ft.Container(hint(f'Sketch unavailable: {ex}', self.t), padding=10)
        labels = [f.label for f in features if f.label]
        self.labels.value = (', '.join(labels[:60]) + (f' … ({len(labels)} in total)' if len(labels) > 60 else '')) \
            if labels else '(none)'
        self.table_box.controls = [self._attr_table(layer, features)]
        self.control.visible = True

    def _attr_table(self, layer, features):
        if not layer.columns:
            return hint('This layer has no attribute table.', self.t)
        names = [c.name for c in layer.columns]
        rows = []
        for f in features[:MAX_ROWS]:
            rows.append(ft.DataRow(cells=[ft.DataCell(ft.Text('' if f.attrs.get(n) is None else str(f.attrs.get(n)),
                                                              size=11)) for n in names]))
        tbl = ft.DataTable(columns=[ft.DataColumn(ft.Text(n, size=11, weight=ft.FontWeight.BOLD)) for n in names],
                           rows=rows, heading_row_height=28, data_row_min_height=22, data_row_max_height=26,
                           column_spacing=14)
        more = len(features) - MAX_ROWS
        return ft.Column([tbl] + ([hint(f'First {MAX_ROWS} of {len(features)} rows shown.', self.t)] if more > 0 else []),
                         spacing=4)

    def hide(self):
        self._index = None
        self.control.visible = False

    @property
    def index(self):
        return self._index
