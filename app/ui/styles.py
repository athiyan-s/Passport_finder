"""Clean, modern Windows 11 studio light theme stylesheet for Passport Photo Finder."""

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #f1f5f9;
    color: #0f172a;
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
    font-size: 13px;
}

QWidget {
    color: #0f172a;
}

/* ── Top Header Bar ── */
#TopBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e8f0;
}

#BrandBadge {
    background-color: #2563eb;
    color: #ffffff;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 800;
    padding: 4px 9px;
}

#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #0f172a;
}

#HomeInput {
    background-color: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 12px;
    color: #1e293b;
    font-size: 12.5px;
    min-height: 22px;
}

#CachePill {
    background-color: #f1f5f9;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 5px 12px;
    color: #475569;
    font-size: 12px;
    font-weight: 600;
}

#VersionButton {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 5px 11px;
    color: #475569;
    font-size: 12px;
    font-weight: 600;
}

#VersionButton:hover {
    background-color: #eff6ff;
    border-color: #bfdbfe;
    color: #1d4ed8;
}

#UpdateBanner {
    background-color: #eff6ff;
    border-bottom: 1px solid #bfdbfe;
}

#UpdateBannerText {
    color: #1e40af;
    font-size: 13px;
    font-weight: 600;
}

#UpdateNowButton {
    background-color: #2563eb;
    border: 1px solid #2563eb;
    border-radius: 7px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 700;
    padding: 5px 14px;
}

#UpdateNowButton:hover {
    background-color: #1d4ed8;
}

/* ── Cards & Containers ── */
#SideCard, #StatusBarFrame, #PreviewCard, #MetaBox {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

#CardHeading {
    font-size: 13px;
    font-weight: 700;
    color: #0f172a;
}

#SectionSubtitle {
    font-size: 13px;
    font-weight: 600;
    color: #334155;
}

#DialogTitle {
    font-size: 18px;
    font-weight: 700;
    color: #0f172a;
}

#MatchBadgeLarge {
    background-color: #dcfce7;
    color: #15803d;
    border: 1px solid #bbf7d0;
    border-radius: 14px;
    padding: 5px 14px;
    font-weight: 700;
    font-size: 13px;
}

#MutedText {
    color: #64748b;
    font-size: 12px;
}

/* ── Reference Photo Drop Zone ── */
#DropArea {
    background-color: #f8fafc;
    border: 2px dashed #cbd5e1;
    border-radius: 10px;
    color: #64748b;
    padding: 10px;
    font-size: 12.5px;
}

#DropArea:hover, #DropArea[dragActive="true"] {
    border-color: #2563eb;
    background-color: #eff6ff;
    color: #1d4ed8;
}

/* ── Inputs & Dropdowns ── */
QLineEdit, QComboBox, QDateEdit {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    color: #0f172a;
    min-height: 20px;
}

QLineEdit:focus, QComboBox:focus, QDateEdit:focus {
    border: 1.5px solid #2563eb;
}

QComboBox::drop-down, QDateEdit::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #e2e8f0;
    border-top-right-radius: 8px;
    border-bottom-right-radius: 8px;
    background-color: #f8fafc;
}

QComboBox::down-arrow, QDateEdit::down-arrow {
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #475569;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    selection-background-color: #eff6ff;
    selection-color: #1d4ed8;
    color: #0f172a;
    padding: 4px;
}

/* ── Radio Buttons ── */
QRadioButton {
    spacing: 9px;
    font-size: 13px;
    font-weight: 500;
    color: #1e293b;
    padding: 3px 0px;
}

QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border-radius: 9px;
    border: 2px solid #94a3b8;
    background-color: #ffffff;
}

QRadioButton::indicator:hover {
    border-color: #2563eb;
}

QRadioButton::indicator:checked {
    width: 8px;
    height: 8px;
    border-radius: 9px;
    border: 5px solid #2563eb;
    background-color: #ffffff;
}

/* ── Buttons ── */
QPushButton {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 12px;
    color: #1e293b;
    font-weight: 600;
    font-size: 12.5px;
}

QPushButton:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton:pressed {
    background-color: #e2e8f0;
}

QPushButton:disabled {
    background-color: #f8fafc;
    border-color: #e2e8f0;
    color: #94a3b8;
}

#CompactButton {
    padding: 5px 8px;
    font-size: 12px;
    min-width: 0px;
}

#UploadButton {
    background-color: #eff6ff;
    border: 1px solid #bfdbfe;
    color: #1d4ed8;
    font-weight: 700;
    padding: 7px 12px;
}

#UploadButton:hover {
    background-color: #dbeafe;
    border-color: #93c5fd;
}

#PrimaryButton {
    background-color: #2563eb;
    border: 1px solid #2563eb;
    border-radius: 10px;
    color: #ffffff;
    font-size: 14px;
    font-weight: 700;
    padding: 10px 16px;
}

#PrimaryButton:hover {
    background-color: #1d4ed8;
    border-color: #1d4ed8;
}

#PrimaryButton:pressed {
    background-color: #1e40af;
}

#PrimaryButton:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #ffffff;
}

#StopButton {
    background-color: #dc2626;
    border: 1px solid #dc2626;
    border-radius: 10px;
    color: #ffffff;
    font-size: 14px;
    font-weight: 700;
    padding: 10px 16px;
}

#StopButton:hover {
    background-color: #b91c1c;
}

#ExplorerButton {
    background-color: #2563eb;
    border: 1px solid #2563eb;
    border-radius: 7px;
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    padding: 6px 10px;
}

#ExplorerButton:hover {
    background-color: #1d4ed8;
}

#FilterPill {
    background-color: #f1f5f9;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 4px 11px;
    color: #475569;
    font-size: 12px;
    font-weight: 600;
}

#FilterPill:hover {
    background-color: #e2e8f0;
}

#FilterPill:checked {
    background-color: #2563eb;
    border-color: #2563eb;
    color: #ffffff;
}

/* ── Status & Progress ── */
#StatusHeadline {
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
}

QProgressBar {
    background-color: #e2e8f0;
    border: none;
    border-radius: 3px;
    max-height: 5px;
    min-height: 5px;
}

QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 3px;
}

/* ── Results Grid & Match Cards ── */
#ResultsScroll, #ResultsContainer, #SidebarScroll, #SidebarContent {
    background-color: transparent;
    border: none;
}

#MatchCard {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

#MatchCard:hover {
    border: 1.5px solid #3b82f6;
}

#ThumbBox {
    background-color: #f8fafc;
    border: 1px solid #f1f5f9;
    border-radius: 8px;
}

#PhotoNumber {
    font-size: 14px;
    font-weight: 700;
    color: #0f172a;
}

#CardDate {
    font-size: 11.5px;
    font-weight: 600;
    color: #64748b;
}

#FolderPath {
    font-size: 11.5px;
    color: #64748b;
}

#EmptyState {
    background-color: #ffffff;
    border: 1px dashed #cbd5e1;
    border-radius: 12px;
    color: #475569;
    font-size: 13.5px;
    padding: 44px 32px;
    line-height: 1.6;
}

/* ── Scrollbars ── */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 0;
}

QScrollBar::handle:vertical {
    background: #cbd5e1;
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
