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
    w.close()
