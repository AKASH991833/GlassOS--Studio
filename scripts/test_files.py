"""Windows Qt rendering and navigation checks against temporary folders."""
import tempfile,os
from pathlib import Path
from glassos.files import QApplication, Files
from PySide6.QtTest import QTest
app=QApplication([])
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root=Path(tmp)
    for name in ['Design','Projects','Photos','Media','Backups','Reports']:
        (root/name).mkdir()
    w=Files(root,testing=True)
    w.show()
    for _ in range(50):
        QTest.qWait(100)
        if w.count.text()=='6 items':break
    assert w.count.text()=='6 items',w.count.text()
    w.search.setText('pho')
    assert w.count.text()=='1 items',w.count.text()
    w.go(root/'Photos')
    w.travel(-1)
    assert w.path==root and w.forward.isEnabled()
    w.travel(1)
    assert w.path.name=='Photos'
    w.travel(-1)
    QTest.qWait(600)
    def alpha():
        image=w.grab().toImage()
        return image.pixelColor(int(image.width()*.7),int(image.height()*.76)).alpha()
    w.slider.setValue(70)
    low=alpha()
    w.slider.setValue(190)
    high=alpha()
    print('Background alpha',low,high,'window opacity',w.windowOpacity(),flush=True)
    assert 0<low<high<255 and w.windowOpacity()==1
    w.slider.setValue(115)
    w.address.setText('Glass Files / Sample folders')
    w.heading.setText('Sample folders')
    assert w.grab().save('glass-files.png')
    # Render the widget over an original gradient test scene, without OS blur claims.
    from PySide6.QtGui import QImage,QPainter,QColor,QRadialGradient
    from PySide6.QtCore import QRect
    scene=QImage(1200,760,QImage.Format_RGB32)
    scene.fill(QColor('#061229'))
    paint=QPainter(scene)
    for x,y,r,col in [(150,290,500,'#0086ce'),(1150,20,520,'#1abdc6'),(810,735,570,'#995bfa'),(260,850,390,'#205bee')]:
        grad=QRadialGradient(x,y,r)
        grad.setColorAt(0,QColor(col))
        end=QColor(col)
        end.setAlpha(0)
        grad.setColorAt(1,end)
        paint.fillRect(scene.rect(),grad)
    paint.drawPixmap(QRect(100,72,1000,615),w.grab())
    paint.end()
    assert scene.save("Glass-Files-Preview.png")
    w.close()
