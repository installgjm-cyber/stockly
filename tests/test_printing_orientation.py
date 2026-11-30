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

    def test_custom_margins_shrink_and_position_page_inside_paper_area(self):
        destination = printing._destination_rect(
            612,
            792,
            800,
            1100,
            20,
            30,
            840,
            1160,
            100,
            100,
            (10, 20, 30, 40),
        )

        self.assertEqual(destination, (39, 99, 683, 883))

    def test_zero_custom_margins_keep_the_driver_printable_area(self):
        destination = printing._destination_rect(
            100,
            200,
            800,
            1000,
            10,
            20,
            820,
            1040,
            100,
            100,
            (0, 0, 0, 0),
        )

        self.assertEqual(destination, (160, 20, 500, 1000))

    def test_actual_size_is_not_shrunk_to_fit_printable_area(self):
        destination = printing._destination_rect(
            595,
            842,
            580,
            820,
            10,
            15,
            600,
            850,
            72,
            72,
            (0, 0, 0, 0),
            "none",
        )

        self.assertEqual(destination, (10, 15, 595, 842))

    def test_actual_size_centers_only_when_the_page_fits(self):
        destination = printing._destination_rect(
            612,
            792,
            800,
            1100,
            20,
            30,
            840,
            1160,
            72,
            72,
            None,
            "none",
        )

        self.assertEqual(destination, (114, 184, 612, 792))

    def test_margins_larger_than_printable_area_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "lebih besar"):
            printing._destination_rect(
                100,
                200,
                800,
                1000,
                10,
                20,
                820,
                1040,
                100,
                100,
                (300, 0, 0, 0),
            )


if __name__ == "__main__":
    unittest.main()
