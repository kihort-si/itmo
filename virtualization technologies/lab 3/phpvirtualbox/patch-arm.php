<?php
// Avoid reading x86-only platform properties for ARM virtual machines.
$path = '/var/www/endpoints/lib/vboxconnector.php';
$source = file_get_contents($path);
$start = strpos($source, 'private function _machineGetDetails(&$m) {');
$end = strpos($source, 'private function _machineGetBootOrder(&$m) {', $start);
if ($start === false || $end === false) throw new RuntimeException('Unsupported upstream source');
$block = substr($source, $start, $end - $start);
$needle = 'private function _machineGetDetails(&$m) {';
$block = str_replace($needle, $needle . "\n\t\t\$platformArchitecture = (string)\$m->Platform->architecture;\n\t\t\$isX86 = (\$platformArchitecture === 'x86');", $block);
$expressions = [
    '$m->Platform->X86->HPETEnabled',
    '$m->Platform->X86->getHWVirtExProperty(\'Enabled\')',
    '$m->Platform->X86->getHWVirtExProperty(\'NestedPaging\')',
    '$m->Platform->X86->getHWVirtExProperty(\'LargePages\')',
    '$m->Platform->X86->getHWVirtExProperty(\'UnrestrictedExecution\')',
    '$m->Platform->X86->getHWVirtExProperty(\'VPID\')',
    '$m->Platform->X86->getCpuProperty(\'PAE\')',
    '$m->Platform->X86->getCpuProperty(\'HWVirt\')',
];
foreach ($expressions as $expr) {
    if (substr_count($block, $expr) !== 1) throw new RuntimeException('Upstream expression changed: ' . $expr);
    $block = str_replace($expr, '($isX86 ? ' . $expr . ' : null)', $block);
}
$block = str_replace("'CPUCount' => \$m->CPUCount,", "'platformArchitecture' => \$platformArchitecture,\n\t\t\t'CPUCount' => \$m->CPUCount,", $block);
$source = substr_replace($source, $block, $start, $end - $start);
// The upstream settings editor writes x86 properties. Reject before acquiring a VM lock.
$start = strpos($source, 'public function remote_machineSave($args) {');
$pos = strpos($source, '$machine = $this->vbox->findMachine($args[\'id\']);', $start);
if ($start === false || $pos === false) throw new RuntimeException('Save handler changed');
$pos += strlen('$machine = $this->vbox->findMachine($args[\'id\']);');
$source = substr_replace($source, "\n\t\tif ((string)\$machine->Platform->architecture !== 'x86') {\n\t\t\tthrow new Exception('ARM VM settings editing is not supported by this phpVirtualBox version. Use VirtualBox on the host.');\n\t\t}\n", $pos, 0);
file_put_contents($path, $source);
