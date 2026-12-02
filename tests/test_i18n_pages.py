import unittest
import studio_server as app

class LanguagePageTests(unittest.TestCase):
    def test_language_control_is_in_all_page_shells(self):
        for page in (app.page(),app.device_page(),app.prepare_page()):
            self.assertEqual(page.count('id="language-switch"'),1)
            self.assertEqual(page.count('src="/i18n.js"'),1)
            self.assertLess(page.index('>v0.7</span>'),page.index('id="language-switch"'))

if __name__=='__main__':unittest.main()
