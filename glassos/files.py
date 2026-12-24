"""An opt-in translucent file browser. No Explorer hooks or registry writes."""
import ctypes as C
import os
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QDir, QSize, QUrl, QStandardPaths, QTimer, QSettings
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut, QColor, QPainter, QLinearGradient
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QLineEdit,QVBoxLayout,
    QHBoxLayout,QFileSystemModel,QListView,QSlider,QMenu,QSizeGrip,QMessageBox,QFrame)

def acrylic(hwnd):
    """Request immersive acrylic on our own HWND. Availability is OS-dependent."""
    if sys.platform != "win32":
        return False
    class Policy(C.Structure):
        _fields_ = [('mode',C.c_int),('flags',C.c_int),('color',C.c_uint),('animation',C.c_int)]
    class Data(C.Structure):
        _fields_ = [('attribute',C.c_int),('pointer',C.c_void_p),('size',C.c_size_t)]
    try:
        apply = C.windll.user32.SetWindowCompositionAttribute
        apply.argtypes = [C.c_void_p,C.POINTER(Data)]
        apply.restype = C.c_int
        policy = Policy(4,0,0x20241910,0)
        data = Data(19,C.addressof(policy),C.sizeof(policy))
        return bool(apply(int(hwnd),C.byref(data)))
    except (AttributeError,OSError):
        return False

STYLE = """
QWidget {background:transparent;color:white;font:10pt "Segoe UI";}
QFrame#rail {background:rgba(6,16,34,62);border-right:1px solid rgba(255,255,255,35);}
QLabel#heading {font:600 15pt "Segoe UI";}
QLabel#muted {color:#d6e8fa;font:9pt "Segoe UI";}
QPushButton {padding:7px 10px;border:1px solid transparent;border-radius:7px;}
QPushButton[place="true"] {text-align:left;padding:9px;}
QPushButton:hover,QPushButton[active="true"] {background:rgba(155,212,255,52);border-color:rgba(185,218,255,42);}
QPushButton:disabled {color:#94a2af;}
QLineEdit {background:rgba(4,14,32,82);border:1px solid rgba(221,243,255,55);border-radius:8px;padding:8px;}
QListView {border:none;outline:none;show-decoration-selected:1;}
QListView::item {border-radius:8px;padding:5px;}
QListView::item:hover {background:rgba(255,255,255,32);}
QListView::item:selected {background:rgba(76,158,232,125);}
QScrollBar:vertical {background:transparent;width:10px;}
QScrollBar::handle:vertical {background:rgba(255,255,255,100);border-radius:4px;min-height:26px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QSlider::groove:horizontal {height:4px;background:#7f94a9;border-radius:2px;}
QSlider::handle:horizontal {background:#b1e4ff;width:14px;margin:-5px 0;border-radius:7px;}
QMenu {background:rgba(16,33,55,220);padding:5px;border:1px solid #678299;border-radius:9px;}
QMenu::item {padding:8px 28px 8px 14px;}
QMenu::item:selected {background:#345679;border-radius:5px;}
QMessageBox {background:#162538;}
"""

class DragBar(QLabel):
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.window().windowHandle().startSystemMove()
    def mouseDoubleClickEvent(self,event):
        self.window().toggle()

class Files(QWidget):
    def __init__(self,start=None,testing=False):
        super().__init__()
        self.testing=testing
        self.setWindowTitle("Glass Files")
        self.setWindowFlags(Qt.Window|Qt.FramelessWindowHint|Qt.WindowMinMaxButtonsHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.resize(1000,615)
        self.setMinimumSize(740,440)
        self.history=[]
        self.cursor=-1
        self.places={}
        self.settings=QSettings("GlassOS Studio","Glass Files")
        self.tint=115 if testing else int(self.settings.value("tint",115))
        self.blur=False
        outer=QVBoxLayout(self)
        outer.setContentsMargins(1,1,1,1)
        outer.setSpacing(0)
        title=QHBoxLayout()
        title.setContentsMargins(18,6,8,6)
        title.addWidget(DragBar("◆    Glass Files"),1)
        for symbol,tip,fn in [('—','Minimize',self.showMinimized),('□','Maximize or restore',self.toggle),('×','Close',self.close)]:
            title.addWidget(self.button(symbol,fn,tip))
        outer.addLayout(title)
        row=QHBoxLayout()
        row.setSpacing(0)
        outer.addLayout(row,1)
        rail=QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(172)
        row.addWidget(rail)
        left=QVBoxLayout(rail)
        left.setContentsMargins(12,17,12,16)
        left.addWidget(self.label("   PLACES"))
        for label,kind in [('Home','Home'),('Desktop','Desktop'),('Documents','Documents'),('Downloads','Download'),
                           ('Pictures','Pictures'),('Music','Music'),('Videos','Movies')]:
            path=QStandardPaths.writableLocation(getattr(QStandardPaths,kind+'Location'))
            if path and Path(path).is_dir():
                b=self.button(label,lambda p=path:self.go(p),path)
                b.setProperty("place",True)
                self.places[b]=Path(path)
                left.addWidget(b)
        left.addStretch()
        left.addWidget(self.button("Drives  ▾",self.drives,"Browse volumes"))
        right=QVBoxLayout()
        right.setContentsMargins(18,12,18,4)
        right.setSpacing(11)
        row.addLayout(right,1)
        nav=QHBoxLayout()
        self.back=self.button('←',lambda:self.travel(-1),'Back')
        self.forward=self.button('→',lambda:self.travel(1),'Forward')
        for b in [self.back,self.forward,self.button('↑',lambda:self.go(self.path.parent),'Parent folder')]:
            nav.addWidget(b)
        self.address=QLineEdit()
        self.address.returnPressed.connect(lambda:self.go(self.address.text()))
        nav.addWidget(self.address,1)
        self.search=QLineEdit()
        self.search.setPlaceholderText("Filter folder")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(172)
        nav.addWidget(self.search)
        right.addLayout(nav)
        heading=QHBoxLayout()
        self.heading=self.label('','heading')
        heading.addWidget(self.heading,1)
        heading.addWidget(self.button("Open in Explorer",lambda:self.open_path(self.path),"Open this folder in Windows"))
        right.addLayout(heading)
        self.model=QFileSystemModel(self)
        self.model.setReadOnly(True)
        self.model.setFilter(QDir.AllEntries|QDir.NoDotAndDotDot|QDir.AllDirs)
        self.model.sort(0,Qt.AscendingOrder)
        self.view=QListView()
        self.view.setModel(self.model)
        self.view.setViewMode(QListView.IconMode)
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setIconSize(QSize(52,52))
        self.view.setGridSize(QSize(126,98))
        self.view.setSpacing(4)
        self.view.setWordWrap(False)
        self.view.setTextElideMode(Qt.ElideMiddle)
        self.view.viewport().setAutoFillBackground(False)
        self.view.activated.connect(self.activate)
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.menu)
        self.search.textChanged.connect(self.filter)
        self.model.directoryLoaded.connect(lambda *_:self.filter())
        self.model.rowsInserted.connect(lambda *_:QTimer.singleShot(0,self.filter))
        self.model.rowsRemoved.connect(lambda *_:QTimer.singleShot(0,self.filter))
        right.addWidget(self.view,1)
        foot=QHBoxLayout()
        self.count=self.label('')
        self.mode=self.label('Glass')
        foot.addWidget(self.count,1)
        foot.addWidget(self.mode)
        foot.addSpacing(14)
        foot.addWidget(self.label('Tint'))
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(45,245)
        self.slider.setValue(self.tint)
        self.slider.setFixedWidth(132)
        self.slider.valueChanged.connect(self.set_tint)
        foot.addWidget(self.slider)
        foot.addWidget(QSizeGrip(self))
        right.addLayout(foot)
        for key,action in [('Alt+Left',lambda:self.travel(-1)),('Alt+Right',lambda:self.travel(1)),
                           ('Ctrl+L',lambda:(self.address.setFocus(),self.address.selectAll())),
                           ('Ctrl+F',self.search.setFocus),('Esc',self.search.clear)]:
            QShortcut(QKeySequence(key),self,activated=action)
        self.go(start or Path.home())

    def label(self,text,name='muted'):
        w=QLabel(text)
        w.setTextFormat(Qt.PlainText)
        w.setObjectName(name)
        return w

    def button(self,text,fn,tip):
        b=QPushButton(text)
        b.setToolTip(tip)
        b.clicked.connect(lambda checked=False:fn())
        return b

    def showEvent(self,event):
        super().showEvent(event)
        self.blur=acrylic(self.winId())
        self.mode.setText('Acrylic requested' if self.blur else 'Clear glass')

    def toggle(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def set_tint(self,n):
        self.tint=n
        if not self.testing:
            self.settings.setValue("tint",n)
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        gradient=QLinearGradient(0,0,0,self.height())
        gradient.setColorAt(0,QColor(21,39,61,min(255,self.tint+30)))
        gradient.setColorAt(1,QColor(6,15,32,self.tint))
        p.setBrush(gradient)
        p.setPen(QColor(223,244,255,105))
        p.drawRoundedRect(self.rect().adjusted(0,0,-1,-1),12,12)
        p.end()

    def go(self,path,record=True):
        path=Path(path).expanduser()
        if not path.is_absolute():
            path=self.path/path
        path=Path(os.path.abspath(path))
        try:
            with os.scandir(path):
                pass
        except OSError as e:
            QMessageBox.warning(self,'Cannot open folder',str(e))
            return False
        self.path=path
        if record:
            self.history=self.history[:self.cursor+1]+[path]
            self.cursor+=1
        self.back.setEnabled(self.cursor>0)
        self.forward.setEnabled(self.cursor<len(self.history)-1)
        self.address.setText(str(path))
        self.heading.setText(self.heading.fontMetrics().elidedText(path.name or str(path),Qt.ElideMiddle,310))
        self.search.clear()
        self.view.setRootIndex(self.model.setRootPath(str(path)))
        self.view.scrollToTop()
        for b,location in self.places.items():
            b.setProperty("active",path==location)
            b.style().unpolish(b)
            b.style().polish(b)
        self.filter()
        return True

    def travel(self,delta):
        old=self.cursor
        if 0<=old+delta<len(self.history):
            self.cursor+=delta
            if not self.go(self.history[self.cursor],False):
                self.cursor=old

    def filter(self):
        term=self.search.text().casefold()
        root=self.view.rootIndex()
        total=self.model.rowCount(root)
        visible=0
        for i in range(total):
            match=term in self.model.fileName(self.model.index(i,0,root)).casefold()
            self.view.setRowHidden(i,not match)
            visible+=int(match)
        self.count.setText(f"{visible} items" if visible else "No matches" if term else "No items")

    def open_path(self,path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self,"Open","Windows could not open this item.")

    def activate(self,index):
        path=Path(self.model.filePath(index))
        if path.is_dir():
            self.go(path)
        elif QMessageBox.question(self,"Open file",f"Open {path.name} with its default application?")==QMessageBox.Yes:
            self.open_path(path)

    def popup(self,actions,pos):
        menu=QMenu(self)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        for title,fn in actions:
            menu.addAction(title,fn)
        menu.exec(pos)
        menu.deleteLater()

    def drives(self):
        self.popup([(d.absoluteFilePath(),lambda checked=False,p=d.absoluteFilePath():self.go(p)) for d in QDir.drives()],
                   self.sender().mapToGlobal(self.sender().rect().topLeft()) if self.sender() else self.mapToGlobal(self.rect().center()))

    def menu(self,pos):
        idx=self.view.indexAt(pos)
        path=Path(self.model.filePath(idx)) if idx.isValid() else self.path
        actions=[("Copy path",lambda:QApplication.clipboard().setText(str(path))),
                 ("Show folder in Explorer",lambda:self.open_path(path if path.is_dir() else path.parent))]
        if idx.isValid():
            actions.insert(0,("Open",lambda:self.activate(idx)))
        self.popup(actions,self.view.viewport().mapToGlobal(pos))

def run():
    app=QApplication([sys.argv[0]])
    window=Files()
    window.show()
    return app.exec()
