from shell_editing import valid_word,spelling_suggestions

def test_only_a_bounded_word_reaches_dictionary():
    for word in ('navegadr','acentuacao','coração','guarda-chuva'):
        assert valid_word(word)
    for word in ('','duas palavras','https://example.org','123456','a'*65,None):
        assert not valid_word(word)
        assert spelling_suggestions(word)['status']=='INVALID_WORD'
