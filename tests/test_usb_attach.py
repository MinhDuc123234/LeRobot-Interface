"""USB identity assignment checks without opening robot hardware."""
import unittest
from unittest.mock import patch
import studio_server as app

class UsbAttachTests(unittest.TestCase):
 def test_cannot_assign_same_usb_to_both_roles(self):
  identity=r'USB\VID_1234&PID_ABCD\SERIAL01'
  with patch.object(app,'read_robot_ports',return_value={'follower':{'port':'COM8','identity':identity}}),patch.object(app,'windows_serial_devices',return_value=[{'path':'COM8','identity':identity}]):
   with self.assertRaisesRegex(ValueError,'Follower'):
    app.save_windows_robot_port('leader','COM8',identity)

if __name__=='__main__':unittest.main()
