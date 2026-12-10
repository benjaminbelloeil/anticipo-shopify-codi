#!/usr/bin/env python3
import aws_cdk as cdk

from stacks.anticipo_stack import AnticipoStack

app = cdk.App()
AnticipoStack(app, "AnticipoStack")
app.synth()
