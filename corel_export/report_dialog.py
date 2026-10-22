"""One real email-report action for runtime errors and delivery smoke tests."""
import queue
import threading
import traceback
import tkinter as tk
from tkinter import ttk
try:
    from .setup_report import SetupReport, send_report, SUPPORT_EMAIL
    from .version import VERSION
except ImportError:
    from setup_report import SetupReport, send_report, SUPPORT_EMAIL
    from version import VERSION


def create_report(error, stage, details=None, component='plugin'):
    report = SetupReport(VERSION, component=component)
    report.error(stage, error if isinstance(error, BaseException) else RuntimeError(str(error)))
    if details:report.add('details', details)
    return report


def show_failure(parent, error, stage, details=None, *, component='plugin'):
    return show_report(parent, create_report(error, stage, details, component))


def show_report(parent, report, *, auto_send=False):
    own_root = parent is None
    window = tk.Tk() if own_root else tk.Toplevel(parent)
    window.title('CorelDXF ' + VERSION + ' — отчёт об ошибке')
    window.geometry('760x620');window.minsize(650,500)
    window.report = report
    frame = ttk.Frame(window,padding=18);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Отчёт об ошибке',font=('Segoe UI',17,'bold')).pack(anchor='w')
    ttk.Label(frame,text='По кнопке отчёт будет отправлен через Web3Forms на '+SUPPORT_EMAIL+
              '. Чертежи и ключи лицензии не передаются.',wraplength=700).pack(anchor='w',pady=10)
    from tkinter.scrolledtext import ScrolledText
    preview=ScrolledText(frame,wrap='word',height=16)
    preview.pack(fill='both',expand=True)
    preview.insert('1.0',report.text_path.read_text(encoding='utf-8-sig') if report.text_path.exists() else str(report.data))
    preview.configure(state='disabled')
    status=tk.StringVar(value='Отчёт сохранён. Нажмите «Отправить на почту».')
    ttk.Label(frame,textvariable=status,wraplength=700).pack(anchor='w',pady=12)
    row=ttk.Frame(frame);row.pack(fill='x')
    events=queue.Queue();state={'sending':False,'timer':None}
    def send():
        if state['sending']:return
        state['sending']=True;button.configure(state='disabled');status.set('Отправка на '+SUPPORT_EMAIL+'…')
        def worker():
            try:events.put(('sent',send_report(report)))
            except Exception as error:events.put(('error',str(error)))
        threading.Thread(target=worker,daemon=True).start()
    button=ttk.Button(row,text='Отправить на почту',command=send);button.pack(side='left')
    def close():
        if state['sending']:
            status.set('Ожидаю ответа сервиса, не более 25 секунд. Отчёт сохранён.');return
        window.destroy()
    ttk.Button(row,text='Закрыть',command=close).pack(side='right')
    window.protocol('WM_DELETE_WINDOW',close)
    def poll():
        while not events.empty():
            kind,data=events.get_nowait();state['sending']=False
            if kind=='sent':status.set('Сервис принял отчёт для '+SUPPORT_EMAIL+'. Номер: '+report.id[:8])
            else:
                status.set('Приём не подтверждён: '+data+'. Отчёт сохранён; можно повторить отправку.')
                button.configure(state='normal',text='Повторить отправку')
        state['timer']=window.after(100,poll)
    def destroyed(event):
        if event.widget is window and state['timer'] is not None:
            try:window.after_cancel(state['timer'])
            except tk.TclError:pass
            state['timer']=None
    window.bind('<Destroy>',destroyed,add='+')
    state['timer']=window.after(100,poll)
    if auto_send:window.after_idle(send)
    if own_root:window.mainloop()
    return window


def attach_callback_errors(root, component):
    def callback_error(kind,error,tb):
        show_failure(root,error,'ui_callback',{'traceback':''.join(traceback.format_exception(kind,error,tb))},component=component)
    root.report_callback_exception=callback_error


def delivery_self_test(component='plugin'):
    show_failure(None,RuntimeError('ТЕСТ ДОСТАВКИ. Имитирована только ошибка. Отправка кнопкой настоящая. Установка и изменение чертежей не выполняются.'),
                 'delivery_self_test',{'test':True},component=component)
