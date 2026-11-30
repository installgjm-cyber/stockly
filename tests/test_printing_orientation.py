import ctypes
import unittest

from maz_print import printing


class PrintingOrientationTests(unittest.TestCase):
    def test_pdf_page_dimensions_set_default_orientation(self):
        self.assertTrue(printing._landscape_for_page(842, 595, None))
        self.assertFalse(printing._landscape_for_page(595, 842, None))

    def test_ipp_orientation_overrides_pdf_page_dimensions(self):
        self.assertFalse(printing._landscape_for_page(842, 595, 3))
        self.assertTrue(printing._landscape_for_page(595, 842, 4))
        self.assertFalse(printing._landscape_for_page(842, 595, 6))
        self.assertTrue(printing._landscape_for_page(595, 842, 5))

    def test_devmode_orientation_preserves_other_printer_flags(self):
        buffer = ctypes.create_string_buffer(
            ctypes.sizeof(printing.DEVMODEWPrintSettings)
        )
        devmode = ctypes.cast(
            buffer, ctypes.POINTER(printing.DEVMODEWPrintSettings)
        ).contents
        devmode.fields = 0x40

        printing._apply_devmode_orientation(buffer, True)

        self.assertEqual(devmode.orientation, printing.DMORIENT_LANDSCAPE)
        self.assertEqual(devmode.fields, 0x40 | printing.DM_ORIENTATION)

    def test_devmode_color_mode_sets_color_flag_and_value(self):
        buffer = ctypes.create_string_buffer(
            ctypes.sizeof(printing.DEVMODEWPrintSettings)
        )
        devmode = ctypes.cast(
            buffer, ctypes.POINTER(printing.DEVMODEWPrintSettings)
        ).contents

        printing._apply_devmode_color(buffer, "color")

        self.assertEqual(devmode.color, printing.DMCOLOR_COLOR)
        self.assertEqual(devmode.fields, printing.DM_COLOR)

        printing._apply_devmode_color(buffer, "monochrome")

        self.assertEqual(devmode.color, printing.DMCOLOR_MONOCHROME)
        self.assertEqual(devmode.fields, printing.DM_COLOR)


if __name__ == "__main__":
    unittest.main()
