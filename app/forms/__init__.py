from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import InputRequired, Length, Optional, Regexp


def text(label, size, optional=False):
    return StringField(
        label,
        validators=[
            Optional() if optional else InputRequired(),
            Length(min=0 if optional else 1, max=size),
        ],
        filters=[lambda value: value.strip() if value else value],
    )


def identifier(label, size):
    return StringField(
        label,
        validators=[
            InputRequired(),
            Length(max=size),
            Regexp(r"^[A-Za-z0-9_-]+$", message="仅使用字母、数字、下划线或短横线。"),
        ],
    )


class EmptyForm(FlaskForm):
    pass


class LoginForm(FlaskForm):
    user_id = text("用户 ID", 20)
    password = PasswordField("密码", validators=[InputRequired(), Length(max=128)])


class ReaderForm(FlaskForm):
    user_id = identifier("用户 ID", 20)
    name = text("姓名", 20)
    password = PasswordField(
        "初始密码", validators=[InputRequired(), Length(min=8, max=128)]
    )


class ReaderUpdateForm(FlaskForm):
    name = text("姓名", 20)
    status = SelectField("账号状态", choices=[("0", "正常"), ("1", "挂起")])


class CategoryForm(FlaskForm):
    category_name = text("分类名称", 50)


class BookUpdateForm(FlaskForm):
    title = text("书名", 100)
    author = text("作者", 50)
    category_id = SelectField("分类", choices=[])
    description = TextAreaField(
        "简介", validators=[Optional(strip_whitespace=False), Length(max=5000)]
    )


class BookForm(BookUpdateForm):
    book_id = identifier("图书 ID", 20)


class CopyUpdateForm(FlaskForm):
    location = text("馆藏位置", 50)
    status = SelectField(
        "副本状态", choices=[("0", "在架"), ("1", "借出"), ("2", "遗失")]
    )


class CopyForm(CopyUpdateForm):
    copy_id = identifier("副本 ID", 20)
    barcode = identifier("条码", 30)
    book_id = identifier("图书 ID", 20)
    status = SelectField("初始状态", choices=[("0", "在架"), ("2", "遗失")])


class BorrowForm(FlaskForm):
    user_id = text("读者 ID", 20)
    barcode = text("副本条码", 30)


class ReturnForm(FlaskForm):
    barcode = text("副本条码", 30)
