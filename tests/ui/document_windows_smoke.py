# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json,sys,tempfile
from shiboken6 import isValid
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import QTimer,Qt,QPoint
from PySide6.QtCore import QEvent,QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from spikes.project_creation import ProjectCreation
import spikes.desktop as desktop
folder=tempfile.TemporaryDirectory();node=Path(folder.name)/'node.json'
projects=[ProjectCreation(node).create('Projekt '+str(i),str(Path(folder.name)/str(i)),str(uuid4()))['id'] for i in range(2)]
original=QApplication.exec
state={'stage':0,'busy':False}
def run(app):
 def poll():
  if state['busy']:return
  views=[v for w in app.topLevelWidgets() if w.isVisible() for v in w.findChildren(QWebEngineView)]
  if not views:return
  state['busy']=True
  if state['stage']==0:
   def ready(value):
    state['busy']=False
    if value!='ready':return
    state['first']=views[0];state['stage']=1
    views[0].page().runJavaScript("sessionStorage.setItem('document-window-smoke','parent');openRegisteredProject("+json.dumps(projects[0])+')')
   views[0].page().runJavaScript("typeof openDocumentWindow==='function'?'ready':''",ready)
  elif state['stage']==1:
   def locate(value):
    state['busy']=False
    if not value:return
    x,y=json.loads(value);state['stage']=2

    for kind in [QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease]:
     QApplication.sendEvent(state['first'].focusProxy(),QMouseEvent(kind,QPointF(x,y),QPointF(x,y),Qt.MouseButton.LeftButton,Qt.MouseButton.LeftButton if kind==QEvent.Type.MouseButtonPress else Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier))
   state['first'].page().runJavaScript("(()=>{if(activeProject?.id!=="+json.dumps(projects[0])+")return '';selectMainTab(document.querySelector('#preview-tab'));const r=document.querySelector('#document-new-window').getBoundingClientRect();return JSON.stringify([r.x+r.width/2,r.y+r.height/2]);})()",locate)
  elif state['stage']==2:
   state['busy']=False
   if len(views)<2:return
   state['child']=next(v for v in views if v!=state['first']);state['stage']=3
  elif state['stage']==3:
   def opened(value):
    state['busy']=False
    if value!=projects[0]:
     state['child'].page().runJavaScript("JSON.stringify({url:location.href,ready:document.readyState,text:document.body?.innerText.slice(0,200),status:document.querySelector('#project-status')?.textContent})",lambda v:print(v,flush=True));return
    state['stage']=4;state['child'].page().runJavaScript('openRegisteredProject('+json.dumps(projects[1])+')')
   state['child'].page().runJavaScript("typeof activeProject==='undefined'?'':activeProject?.id",opened)
  elif state['stage']==4:
   def switched(value):
    state['busy']=False
    if json.loads(value or 'null')!=[projects[1],None]:return
    state['stage']=5
    def unchanged(value):
     if value!=projects[0]:return app.exit(4)
     print('PASS: two real Qt windows, independent projects',flush=True)
     state['child'].window().close()
     QTimer.singleShot(500,lambda:app.exit(0) if not isValid(state['child']) else app.exit(5))
    state['first'].page().runJavaScript('activeProject.id',unchanged)
   state['child'].page().runJavaScript("JSON.stringify([activeProject?.id,sessionStorage.getItem('document-window-smoke')])",switched)
  else:state['busy']=False
 timer=QTimer();timer.timeout.connect(poll);timer.start(150)
 QTimer.singleShot(20000,lambda:(print('TIMEOUT',state,flush=True),app.exit(3)))
 return original()
QApplication.exec=run
sys.argv=['desktop','--node',str(node)]
raise SystemExit(desktop.main())
