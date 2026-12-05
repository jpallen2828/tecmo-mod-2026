import pytest

@pytest.fixture(autouse=True)
def forbid_graphical_dialogs(monkeypatch):
    """Source-checkout tests must never launch native dialogs or windows."""
    import tkinter
    from tkinter import messagebox,filedialog
    def blocked(*args,**kwargs):
        raise AssertionError('Graphical UI access is prohibited in automated tests')
    monkeypatch.setattr(tkinter,'Tk',blocked)
    for name in ('showerror','showinfo','showwarning','askyesno','askokcancel'):
        monkeypatch.setattr(messagebox,name,blocked)
    monkeypatch.setattr(filedialog,'askopenfilename',blocked)
