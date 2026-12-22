"""Consistent interactive columns with optional default sorting."""
from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QColor, QPalette, QPen
from PySide6.QtWidgets import (QHeaderView, QStyle, QStyledItemDelegate, QStyleFactory,
                               QStyleOptionViewItem, QTreeWidgetItem)

SELECTION_COLOR = '#E3D2FF'
SELECTION_OUTLINE = '#7950B3'


class CheckStateSortItem(QTreeWidgetItem):
    """Sort checkbox columns by state while keeping normal text sorting."""
    def __lt__(self, other):
        tree = self.treeWidget()
        if tree is not None:
            column = tree.sortColumn()
            left = self.data(column, Qt.ItemDataRole.CheckStateRole)
            right = other.data(column, Qt.ItemDataRole.CheckStateRole)
            if left is not None or right is not None:
                return (int(left) if left is not None else -1) < (int(right) if right is not None else -1)
            return self.text(column) < other.text(column)
        return False


class GridColumnFill(QObject):
    """Fill spare width without locking the last column into Qt's Stretch mode."""
    def __init__(self, tree):
        super().__init__(tree)
        self.tree = tree
        self.adjusting = False
        self.widths = {column: tree.columnWidth(column) for column in range(tree.columnCount())}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.fill)
        tree.installEventFilter(self)
        tree.viewport().installEventFilter(self)
        tree.header().sectionResized.connect(self.column_resized)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Resize):
            self.timer.start(0)
        return False

    def column_resized(self, column, old, width):
        if not self.adjusting:
            self.widths[column] = width
            if column != self.tree.columnCount() - 1:
                self.timer.start(0)

    def fill(self):
        header = self.tree.header()
        visible = [header.logicalIndex(i) for i in range(header.count()) if not header.isSectionHidden(header.logicalIndex(i))]
        if not visible or not self.tree.isVisible():
            return
        last = visible[-1]
        width = max(self.widths.get(last, header.defaultSectionSize()),
                    self.tree.viewport().width() - sum(header.sectionSize(column) for column in visible[:-1]))
        self.adjusting = True
        try:
            header.resizeSection(last, width)
        finally:
            self.adjusting = False


class StatusDelegate(QStyledItemDelegate):
    def __init__(self, tree):
        super().__init__(tree)
        # Qt's macOS style leaves item-view checkbox indicators blank.
        self.check_style = None
        if tree.style().name() == 'macos':
            self.check_style = QStyleFactory.create('Fusion')
            self.check_style.setParent(self)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        foreground = index.data(Qt.ItemDataRole.ForegroundRole)
        option.palette.setColor(QPalette.ColorRole.HighlightedText,
                                foreground.color() if foreground is not None else QColor('#1f2937'))
        option.palette.setColor(QPalette.ColorRole.Highlight, QColor(SELECTION_COLOR))

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if self.check_style is not None and index.data(Qt.ItemDataRole.CheckStateRole) is not None:
            check = QStyleOptionViewItem(option)
            self.initStyleOption(check, index)
            style = self.parent().style()
            check.rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemCheckIndicator,
                                              check, self.parent())
            check.state &= ~(QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_Selected)
            check.state |= {
                Qt.CheckState.Unchecked: QStyle.StateFlag.State_Off,
                Qt.CheckState.PartiallyChecked: QStyle.StateFlag.State_NoChange,
                Qt.CheckState.Checked: QStyle.StateFlag.State_On,
            }[check.checkState]
            self.check_style.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck,
                                           check, painter, self.parent())
        if option.state & QStyle.StateFlag.State_Selected:
            painter.save()
            painter.setPen(QPen(QColor(SELECTION_OUTLINE), 1))
            rect = option.rect.adjusted(0, 0, -1, -1)
            painter.drawLine(rect.topLeft(), rect.topRight())
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            header = self.parent().header()
            visible = [header.logicalIndex(i) for i in range(header.count()) if not header.isSectionHidden(header.logicalIndex(i))]
            if index.column() == visible[0]:
                painter.drawLine(rect.topLeft(), rect.bottomLeft())
            if index.column() == visible[-1]:
                painter.drawLine(rect.topRight(), rect.bottomRight())
            painter.restore()


def configure_grid(tree, *, default_sort_column=None):
    tree.setItemDelegate(StatusDelegate(tree))
    tree.setStyleSheet(f'QTreeView::item:selected {{ background-color: {SELECTION_COLOR}; }}')
    header = tree.header()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)
    header.setSectionsClickable(True)
    header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
    header.setSortIndicatorShown(False)
    tree._grid_column_fill = GridColumnFill(tree)

    def sort_column(column):
        previous = getattr(tree, '_grid_user_sort', None)
        order = (Qt.SortOrder.DescendingOrder if previous == (column, Qt.SortOrder.AscendingOrder)
                 else Qt.SortOrder.AscendingOrder)
        tree._grid_user_sort = (column, order)
        tree.setSortingEnabled(True)
        tree.sortByColumn(column, order)
        header.setSortIndicatorShown(True)

    header.sectionClicked.connect(sort_column)
    if default_sort_column is not None:
        sort_column(default_sort_column)
