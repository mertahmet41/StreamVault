"""
Studio-grade dark stylesheet (QSS) for StreamVault.
"""

STUDIO_DARK_QSS = """
QMainWindow, QWidget#RootContainer {
    background-color: #0B0F17;
    color: #E2E8F0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #E2E8F0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

/* Sidebar */
QFrame#Sidebar {
    background-color: #0F1623;
    border-right: 1px solid #1E293B;
}

QLabel#BrandTitle {
    color: #F8FAFC;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.6px;
}

QLabel#BrandSubtitle {
    color: #38BDF8;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.8px;
}

QPushButton[navButton="true"] {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 10px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}

QPushButton[navButton="true"]:hover {
    background-color: #162033;
    color: #E2E8F0;
}

QPushButton[navButton="true"]:checked {
    background-color: #132A46;
    color: #38BDF8;
    border: 1px solid #0284C7;
}

/* Cards & Panels */
QFrame[card="true"] {
    background-color: #121A28;
    border: 1px solid #1E293B;
    border-radius: 9px;
}

QFrame#PreviewCard {
    background-color: #0F1724;
    border: 1px solid #23324B;
    border-radius: 8px;
}

QFrame#BottomStatusPanel {
    background-color: #0F1623;
    border-top: 1px solid #1E293B;
}

QLabel[sectionTitle="true"] {
    color: #F8FAFC;
    font-size: 18px;
    font-weight: 700;
}

QLabel[sectionDesc="true"] {
    color: #94A3B8;
    font-size: 12px;
}

QLabel[cardHeader="true"] {
    color: #F1F5F9;
    font-size: 13px;
    font-weight: 700;
}

QLabel[muted="true"] {
    color: #94A3B8;
    font-size: 12px;
}

QLabel#BadgePill {
    background-color: #132A46;
    color: #38BDF8;
    border: 1px solid #0369A1;
    border-radius: 5px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 700;
}

/* Inputs */
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #0B111C;
    color: #F1F5F9;
    border: 1px solid #26354D;
    border-radius: 6px;
    padding: 7px 10px;
    selection-background-color: #0284C7;
}

QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 1px solid #0EA5E9;
    background-color: #0D1422;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #121A28;
    color: #F1F5F9;
    border: 1px solid #26354D;
    selection-background-color: #0284C7;
    outline: 0;
}

/* Buttons */
QPushButton {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #28364D;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #162032;
}

QPushButton:disabled {
    background-color: #141B26;
    color: #475569;
    border-color: #1E293B;
}

QPushButton[btnRole="primary"] {
    background-color: #0284C7;
    color: #FFFFFF;
    border: 1px solid #0EA5E9;
}

QPushButton[btnRole="primary"]:hover {
    background-color: #0369A1;
}

QPushButton[btnRole="primary"]:disabled {
    background-color: #152233;
    color: #475569;
    border-color: #1E293B;
}

QPushButton[btnRole="success"] {
    background-color: #059669;
    color: #FFFFFF;
    border: 1px solid #10B981;
}

QPushButton[btnRole="success"]:hover {
    background-color: #047857;
}

QPushButton[btnRole="danger"] {
    background-color: #B91C1C;
    color: #FFFFFF;
    border: 1px solid #DC2626;
}

QPushButton[btnRole="danger"]:hover {
    background-color: #991B1B;
}

/* Checkboxes */
QCheckBox {
    spacing: 8px;
    color: #CBD5E1;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #334155;
    background-color: #0B111C;
}

QCheckBox::indicator:checked {
    background-color: #0284C7;
    border: 1px solid #38BDF8;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #1E293B;
    background-color: #121A28;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background-color: #0D1420;
    color: #94A3B8;
    border: 1px solid #1E293B;
    border-bottom: none;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #121A28;
    color: #38BDF8;
    border-color: #26354D;
}

QTabBar::tab:hover:!selected {
    color: #E2E8F0;
}

/* Tables */
QTableWidget {
    background-color: #0B111C;
    alternate-background-color: #0F1724;
    gridline-color: #1A2436;
    border: 1px solid #1E293B;
    border-radius: 7px;
    selection-background-color: #132A46;
    selection-color: #F8FAFC;
    outline: 0;
}

QHeaderView::section {
    background-color: #141E30;
    color: #94A3B8;
    font-weight: 700;
    font-size: 11px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #26354D;
    border-right: 1px solid #1A2436;
}

/* Progress Bars */
QProgressBar {
    background-color: #162032;
    border: 1px solid #23324B;
    border-radius: 5px;
    text-align: center;
    color: #F8FAFC;
    font-size: 11px;
    font-weight: 700;
}

QProgressBar::chunk {
    background-color: #0284C7;
    border-radius: 4px;
}

/* Scrollbars */
QScrollBar:vertical {
    background: #0B0F17;
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: #24324A;
    min-height: 28px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: #334766;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: #0B0F17;
    height: 10px;
}

QScrollBar::handle:horizontal {
    background: #24324A;
    min-width: 28px;
    border-radius: 5px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
"""
