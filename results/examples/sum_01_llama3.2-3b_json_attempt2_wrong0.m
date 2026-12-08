model = 'm';
new_system(model);
add_block('simulink/Sources/Constant', [model '/C1']);
set_param([model '/C1'], 'Value', '2');
add_block('simulink/Sources/Constant', [model '/C2']);
set_param([model '/C2'], 'Value', '5');
add_block('simulink/Math Operations/Sum', [model '/Sum']);
set_param([model '/Sum'], 'Inputs', '++');
add_block('simulink/Sinks/To Workspace', [model '/Out']);
set_param([model '/Out'], 'VariableName', 'y', 'SaveFormat', 'Array');
add_line(model, 'C1/1', 'Sum/1');
add_line(model, 'C2/1', 'Sum/2');
set_param(model, 'StopTime', '5.0');
sim(model);


if ~exist('y','var')
    vars = whos;
    for k = 1:numel(vars)
        if strcmp(vars(k).class, 'Simulink.SimulationOutput')
            try
                o = eval(vars(k).name);
                y = o.get('y');
                break
            catch
            end
        end
    end
end
if exist('y','var')
    save('result.mat','y');
end
