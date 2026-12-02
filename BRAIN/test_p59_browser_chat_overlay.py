from browser_chat_overlay import normalize_messages,render_messages

def test_only_two_bounded_plain_messages():
    rows=[{'role':'ai','text':'old'},{'role':'user','text':'test'},
          {'role':'ai','text':'a'*1200}]
    assert normalize_messages(rows)==[('Você','test'),('BRAINNET','a'*900)]

def test_transparent_background_and_reduced_alpha():
    image=render_messages([{'role':'ai','text':'BRAINNET test'}],320,220)
    assert image.mode=='RGBA'
    assert image.getpixel((0,0))[3]==0
    assert image.getchannel('A').crop((0,0,320,40)).getbbox() is None
    lo,hi=image.getchannel('A').getextrema()
    assert lo==0 and 0<hi<255
